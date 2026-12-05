// What the support agent answers, read once where it enters the storefront.
//
// The roles and the case statuses copy `Role` and `CaseStatus` in
// packages/agent-core/src/agent_core/cases.py by hand: a change to one changes
// the other. A status the agent sends that isn't listed here makes every
// answer unreadable, and the chat shows chat_unavailable.
//
// Its test runs with `node --test`. No imports, so `node --test` runs it
// without Next.

export type ChatMessage = {
  id: string
  role: "shopper" | "agent" | "system"
  content: string
  created_at: string
}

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

export type CaseMessages = {
  case_id: string
  status: CaseStatus
  messages: ChatMessage[]
}

const ROLES: readonly ChatMessage["role"][] = ["shopper", "agent", "system"]

const CASE_STATUSES: readonly CaseStatus[] = [
  "open",
  "agent_working",
  "awaiting_approval",
  "handed_off",
  "failed",
  "resolved",
]

const isRole = (value: unknown): value is ChatMessage["role"] =>
  ROLES.some((role) => role === value)

const isCaseStatus = (value: unknown): value is CaseStatus =>
  CASE_STATUSES.some((status) => status === value)

function readChatMessage(body: unknown): ChatMessage | null {
  if (!body || typeof body !== "object") return null
  const id = "id" in body ? body.id : undefined
  const role = "role" in body ? body.role : undefined
  const content = "content" in body ? body.content : undefined
  const createdAt = "created_at" in body ? body.created_at : undefined
  if (
    typeof id !== "string" ||
    !isRole(role) ||
    typeof content !== "string" ||
    typeof createdAt !== "string"
  ) {
    return null
  }
  return { id, role, content, created_at: createdAt }
}

/** The agent's answer to a turn or a handoff, or null if it isn't one. */
export function readAgentTurn(body: unknown): AgentTurn | null {
  if (!body || typeof body !== "object") return null
  const caseId = "case_id" in body ? body.case_id : undefined
  const status = "status" in body ? body.status : undefined
  const reply = readChatMessage("reply" in body ? body.reply : undefined)
  if (typeof caseId !== "string" || !isCaseStatus(status) || !reply) {
    return null
  }
  return { case_id: caseId, reply, status }
}

/** A support case's conversation as the agent sends it, or null if it isn't one. */
export function readCaseMessages(body: unknown): CaseMessages | null {
  if (!body || typeof body !== "object") return null
  const caseId = "case_id" in body ? body.case_id : undefined
  const status = "status" in body ? body.status : undefined
  const listed = "messages" in body ? body.messages : undefined
  if (
    typeof caseId !== "string" ||
    !isCaseStatus(status) ||
    !Array.isArray(listed)
  ) {
    return null
  }
  const messages: ChatMessage[] = []
  for (const item of listed) {
    const message = readChatMessage(item)
    if (!message) return null
    messages.push(message)
  }
  return { case_id: caseId, status, messages }
}
