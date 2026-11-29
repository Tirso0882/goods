import { AgentError, handOff, toShownMessage } from "@lib/chat/agent-client"
import {
  REFUSAL_STATUS,
  chatGuard,
  cookieSecret,
  currentCase,
  json,
  nextCaseCheck,
} from "@lib/chat/chat-route"
import { CLIENT_IP_HEADER, clientIp } from "@lib/chat/client-ip"
import { randomUUID } from "crypto"
import { NextRequest } from "next/server"

// The widget's "talk to a person" button. It hands the current support case
// off as `wants_human`, with no model call, so it is counted against the IP's
// message limit like a message but needs no Turnstile check: it can't open a
// case, only close the one in the cookie.

export const dynamic = "force-dynamic"

export async function POST(request: NextRequest) {
  // Shown to the shopper with an error, so they can quote it if they write in.
  const correlationId = randomUUID()
  const handoffError = (error: string, status: number) =>
    json({ error, correlation_id: correlationId }, status, correlationId)
  const secret = cookieSecret()
  const protection = chatGuard()
  if (!secret || !protection) {
    return handoffError("chat_unavailable", 503)
  }

  const ip = clientIp(
    request.headers.get(CLIENT_IP_HEADER),
    protection.trustedProxies
  )
  const overLimit = await protection.chatGuard.admitMessage(ip)
  if (overLimit) return handoffError(overLimit, REFUSAL_STATUS[overLimit])

  const caseId = await currentCase(secret)
  if (!caseId) return handoffError("no_case", 404)

  try {
    const turn = await handOff(caseId, correlationId)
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
    if (error instanceof AgentError) {
      if (error.status === 409) return handoffError("still_answering", 409)
      // Unknown to the agent, or resolved: there is no conversation to pass on.
      if (error.status === 404 || error.status === 410) {
        return handoffError("no_case", 404)
      }
    }
    console.error(`chat handoff ${correlationId} failed:`, error)
    return handoffError("chat_unavailable", 502)
  }
}
