import "server-only"

import {
  CASE_COOKIE,
  MIN_COOKIE_SECRET_LENGTH,
  readCaseCookie,
  signCaseCookie,
} from "@lib/chat/case-cookie"
import type { CaseStatus } from "@lib/chat/agent-client"
import { readTrustedProxies } from "@lib/chat/client-ip"
import { ChatGuard, type ChatRefusal, readChatLimits } from "@lib/chat/guard"
import { RedisRateLimiter } from "@lib/chat/rate-limit"
import { verifyTurnstileToken } from "@lib/chat/turnstile"
import { cookies } from "next/headers"
import { NextResponse } from "next/server"

// What the chat's routes share: the case cookie, the JSON replies and the
// protection every message passes before any call to the agent.

export const cookieSecret = () => {
  const secret = process.env.CHAT_COOKIE_SECRET ?? ""
  return secret.length >= MIN_COOKIE_SECRET_LENGTH ? secret : null
}

export const json = (body: unknown, status = 200, correlationId?: string) =>
  NextResponse.json(body, {
    status,
    headers: {
      "Cache-Control": "no-store",
      ...(correlationId ? { "X-Correlation-ID": correlationId } : {}),
    },
  })

// The public site key the widget renders the check with.
export const turnstileSiteKey = () => process.env.TURNSTILE_SITE_KEY ?? ""

// Built on first use and kept: one Redis connection per server.
let guard: { chatGuard: ChatGuard; trustedProxies: number } | null = null

export function chatGuard() {
  if (guard) return guard
  try {
    // Every setting is read before the Redis connection is opened, so a wrong
    // one refuses the chat without leaving a connection behind each request.
    const limits = readChatLimits(process.env)
    const trustedProxies = readTrustedProxies(process.env.CHAT_TRUSTED_PROXIES)
    const secret = process.env.TURNSTILE_SECRET_KEY ?? ""
    // Without the site key the widget can't render the check, and without
    // the secret no token passes: either way no case could ever open.
    if (!secret || !turnstileSiteKey()) {
      throw new Error("TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY must be set")
    }
    guard = {
      chatGuard: new ChatGuard({
        limiter: new RedisRateLimiter(
          process.env.REDIS_URL || "redis://localhost:6379",
          "goods:chat:rate:"
        ),
        limits,
        verifyTurnstile: (token, remoteIp) =>
          verifyTurnstileToken(token, { secret, remoteIp }),
      }),
      trustedProxies,
    }
    return guard
  } catch (error) {
    console.error("chat protection misconfigured:", error)
    return null
  }
}

export const REFUSAL_STATUS: Record<ChatRefusal, number> = {
  rate_limited: 429,
  turnstile_required: 403,
  turnstile_failed: 403,
  chat_unavailable: 503,
}

export async function currentCase(secret: string) {
  return readCaseCookie((await cookies()).get(CASE_COOKIE)?.value, secret)
}

export async function rememberCase(caseId: string, secret: string) {
  ;(await cookies()).set(CASE_COOKIE, signCaseCookie(caseId, secret), {
    httpOnly: true,
    sameSite: "strict",
    secure: process.env.NODE_ENV === "production",
    path: "/api/chat",
    maxAge: 60 * 60 * 24 * 7,
  })
}

export async function forgetCase() {
  ;(await cookies()).delete({ name: CASE_COOKIE, path: "/api/chat" })
}

/** The key for the check the next message needs, once the case is closed. */
export const nextCaseCheck = (status: CaseStatus) =>
  status === "handed_off" || status === "resolved"
    ? { turnstile_site_key: turnstileSiteKey() }
    : {}
