// What the chat route answers, read once where it reaches the browser.
import type { ShownMessage } from "@lib/chat/agent-client"

// What the chat route answers with a reply, from a turn or a handoff.
export type ReplyBody = {
  reply?: ShownMessage
  status?: string
  error?: string
  correlation_id?: string
  turnstile_site_key?: string
}

// What the chat route answers with the support case's history.
export type HistoryBody = {
  messages: ShownMessage[]
  status?: string
  turnstile_site_key?: string
}

const SHOWN_ROLES = [
  "shopper",
  "agent",
  "system",
] as const satisfies readonly ShownMessage["role"][]

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null

const isShownRole = (value: unknown): value is ShownMessage["role"] =>
  SHOWN_ROLES.some((role) => role === value)

const optionalString = (value: unknown) =>
  typeof value === "string" ? value : undefined

function readShownMessage(value: unknown): ShownMessage | undefined {
  if (!isRecord(value)) return undefined
  const { id, role, content } = value
  if (typeof id !== "string" || typeof content !== "string") return undefined
  if (!isShownRole(role)) return undefined
  return { id, role, content }
}

/** A reply body, keeping only the fields that have the expected shape. */
export function readReplyBody(value: unknown): ReplyBody {
  if (!isRecord(value)) return {}
  return {
    reply: readShownMessage(value.reply),
    status: optionalString(value.status),
    error: optionalString(value.error),
    correlation_id: optionalString(value.correlation_id),
    turnstile_site_key: optionalString(value.turnstile_site_key),
  }
}

/** A history body, or null when it is not one. */
export function readHistoryBody(value: unknown): HistoryBody | null {
  if (!isRecord(value) || !Array.isArray(value.messages)) return null
  const messages: ShownMessage[] = []
  for (const item of value.messages) {
    const message = readShownMessage(item)
    if (!message) return null
    messages.push(message)
  }
  return {
    messages,
    status: optionalString(value.status),
    turnstile_site_key: optionalString(value.turnstile_site_key),
  }
}
