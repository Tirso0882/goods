import "server-only"

// The storefront server's client for the support agent. The agent has no
// public address: it is reached on the Compose network with a shared secret,
// and only from here.

import {
  type ChatMessage,
  readAgentTurn,
  readCaseMessages,
} from "./agent-answers"

export type {
  AgentTurn,
  CaseMessages,
  CaseStatus,
  ChatMessage,
} from "./agent-answers"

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
  timeoutMs: number,
  read: (body: unknown) => T | null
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
  const answer = read(await response.json())
  if (answer === null) {
    throw new Error(`agent answered ${path} with an unexpected body`)
  }
  return answer
}

export const openCase = (message: string, correlationId: string) =>
  call(
    "/cases",
    { method: "POST", body: { message }, correlationId },
    TURN_TIMEOUT_MS,
    readAgentTurn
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
  call(
    `/cases/${encodeURIComponent(caseId)}/messages`,
    { method: "POST", body: { message, retry }, correlationId },
    TURN_TIMEOUT_MS,
    readAgentTurn
  )

/** The "talk to a person" button: hands the case off, with no model call. */
export const handOff = (caseId: string, correlationId: string) =>
  call(
    `/cases/${encodeURIComponent(caseId)}/handoff`,
    { method: "POST", correlationId },
    READ_TIMEOUT_MS,
    readAgentTurn
  )

export const readMessages = (caseId: string) =>
  call(
    `/cases/${encodeURIComponent(caseId)}/messages`,
    { method: "GET" },
    READ_TIMEOUT_MS,
    readCaseMessages
  )
