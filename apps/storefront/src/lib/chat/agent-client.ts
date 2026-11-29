import "server-only"

// The storefront server's client for the support agent. The agent has no
// public address: it is reached on the Compose network with a shared secret,
// and only from here.

export type ChatMessage = {
  id: string
  role: "shopper" | "agent" | "system"
  content: string
  created_at: string
}

/** A message as the browser sees it. */
export type ShownMessage = Pick<ChatMessage, "id" | "role" | "content">

export const toShownMessage = ({
  id,
  role,
  content,
}: ChatMessage): ShownMessage => ({
  id,
  role,
  content,
})

// A support case's status. `handed_off` and `resolved` take no more
// messages: the next one opens a new case.
export type CaseStatus =
  | "open"
  | "agent_working"
  | "awaiting_approval"
  | "handed_off"
  | "failed"
  | "resolved"

export type AgentTurn = {
  case_id: string
  reply: ChatMessage
  status: CaseStatus
}

/**
 * The agent answered with an error status: 404 for an unknown case, 409
 * while it is answering, 410 for a case that takes no more messages.
 */
export class AgentError extends Error {
  constructor(readonly status: number) {
    super(`agent answered ${status}`)
  }
}

// A turn is one request and one reply; the agent's own budget is 60 s.
const TURN_TIMEOUT_MS = 65_000
const READ_TIMEOUT_MS = 5_000

const agentUrl = () => process.env.AGENT_URL || "http://localhost:8080"

async function call<T>(
  path: string,
  init: { method: "GET" | "POST"; body?: unknown; correlationId?: string },
  timeoutMs: number
): Promise<T> {
  const headers: Record<string, string> = {
    authorization: `Bearer ${process.env.AGENT_STOREFRONT_SECRET ?? ""}`,
  }
  if (init.correlationId) headers["x-correlation-id"] = init.correlationId
  if (init.body !== undefined) headers["content-type"] = "application/json"

  const response = await fetch(`${agentUrl()}${path}`, {
    method: init.method,
    headers,
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
    cache: "no-store",
    signal: AbortSignal.timeout(timeoutMs),
  })
  if (!response.ok) {
    throw new AgentError(response.status)
  }
  return (await response.json()) as T
}

export const openCase = (message: string, correlationId: string) =>
  call<AgentTurn>(
    "/cases",
    { method: "POST", body: { message }, correlationId },
    TURN_TIMEOUT_MS
  )

/**
 * One turn on an open case. `retry` sends again an unanswered message. A
 * closed case answers 410, and the next message must open a new one.
 */
export const sendMessage = (
  caseId: string,
  message: string,
  retry: boolean,
  correlationId: string
) =>
  call<AgentTurn>(
    `/cases/${encodeURIComponent(caseId)}/messages`,
    { method: "POST", body: { message, retry }, correlationId },
    TURN_TIMEOUT_MS
  )

/** The "talk to a person" button: hands the case off, with no model call. */
export const handOff = (caseId: string, correlationId: string) =>
  call<AgentTurn>(
    `/cases/${encodeURIComponent(caseId)}/handoff`,
    { method: "POST", correlationId },
    READ_TIMEOUT_MS
  )

export const readMessages = (caseId: string) =>
  call<{ case_id: string; status: CaseStatus; messages: ChatMessage[] }>(
    `/cases/${encodeURIComponent(caseId)}/messages`,
    { method: "GET" },
    READ_TIMEOUT_MS
  )
