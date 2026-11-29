import {
  AgentError,
  openCase,
  readMessages,
  sendMessage,
  toShownMessage,
} from "@lib/chat/agent-client"
import {
  REFUSAL_STATUS,
  chatGuard,
  cookieSecret,
  currentCase,
  forgetCase,
  json,
  nextCaseCheck,
  rememberCase,
  turnstileSiteKey,
} from "@lib/chat/chat-route"
import { CLIENT_IP_HEADER, clientIp } from "@lib/chat/client-ip"
import { type ChatRefusal } from "@lib/chat/guard"
import { readTurnRequest } from "@lib/chat/turn"
import { randomUUID } from "crypto"
import { NextRequest } from "next/server"

// The chat's only public door. The browser sends just the new message; the
// case ID lives in a signed httpOnly cookie and the history in the agent's
// database (ADR 0020).
//
// Before any call to the agent, every message is counted against its IP's
// limit, and a message that would open a support case needs a Turnstile token
// that passes and a place in the IP's limit on new cases (guard.ts). The IP
// comes from X-Forwarded-For, read from the right as client-ip.ts explains,
// so a client can't pick its own.
//
// A case handed off or resolved takes no more messages. Its history stays on
// screen, and the next message opens a new case through the same check.

export const dynamic = "force-dynamic"

/** The current case's conversation, loaded from the agent. */
export async function GET() {
  const secret = cookieSecret()
  if (!secret) return json({ error: "chat_unavailable" }, 503)

  // Without a case, the next message opens one and needs the check.
  const noCase = { messages: [], turnstile_site_key: turnstileSiteKey() }
  const caseId = await currentCase(secret)
  if (!caseId) return json(noCase)

  try {
    const { status, messages } = await readMessages(caseId)
    return json({
      messages: messages.map(toShownMessage),
      status,
      ...nextCaseCheck(status),
    })
  } catch (error) {
    if (error instanceof AgentError && error.status === 404) {
      // The agent no longer knows the case: start fresh next time.
      await forgetCase()
      return json(noCase)
    }
    console.error("chat history failed:", error)
    return json({ error: "chat_unavailable" }, 502)
  }
}

/** One turn: the shopper's new message in, the agent's reply out. */
export async function POST(request: NextRequest) {
  // Shown to the shopper with an error, so they can quote it if they write in.
  const correlationId = randomUUID()
  const turnError = (error: string, status: number) =>
    json({ error, correlation_id: correlationId }, status, correlationId)
  const refuse = (refusal: ChatRefusal) =>
    refusal === "turnstile_required" || refusal === "turnstile_failed"
      ? json(
          {
            error: refusal,
            correlation_id: correlationId,
            turnstile_site_key: turnstileSiteKey(),
          },
          REFUSAL_STATUS[refusal],
          correlationId
        )
      : turnError(refusal, REFUSAL_STATUS[refusal])
  const secret = cookieSecret()
  const protection = chatGuard()
  if (!secret || !protection) {
    return turnError("chat_unavailable", 503)
  }

  const ip = clientIp(
    request.headers.get(CLIENT_IP_HEADER),
    protection.trustedProxies
  )
  const overLimit = await protection.chatGuard.admitMessage(ip)
  if (overLimit) return refuse(overLimit)

  const turnRequest = readTurnRequest(await request.json().catch(() => null))
  if (!turnRequest) {
    return turnError("invalid_message", 400)
  }
  const { message, retry, turnstileToken } = turnRequest

  try {
    const caseId = await currentCase(secret)
    let turn
    if (caseId) {
      try {
        turn = await sendMessage(caseId, message, retry, correlationId)
      } catch (error) {
        // An unknown case, or one that takes no more messages: open a new one.
        const noCase =
          error instanceof AgentError &&
          (error.status === 404 || error.status === 410)
        if (!noCase) throw error
      }
    }
    if (!turn) {
      // The case's first message: checked once, here, for the whole case.
      const refused = await protection.chatGuard.admitNewCase(
        ip,
        turnstileToken
      )
      if (refused) return refuse(refused)
      turn = await openCase(message, correlationId)
      await rememberCase(turn.case_id, secret)
    }
    return json(
      {
        reply: toShownMessage(turn.reply),
        status: turn.status,
        correlation_id: correlationId,
        ...nextCaseCheck(turn.status),
      },
      200,
      correlationId
    )
  } catch (error) {
    if (error instanceof AgentError && error.status === 409) {
      return turnError("still_answering", 409)
    }
    console.error(`chat turn ${correlationId} failed:`, error)
    return turnError("chat_unavailable", 502)
  }
}
