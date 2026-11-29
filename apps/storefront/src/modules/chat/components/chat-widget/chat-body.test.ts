import assert from "node:assert/strict"
import { test } from "node:test"

import { readHistoryBody, readReplyBody } from "./chat-body.ts"

const REPLY = { id: "msg_1", role: "agent", content: "Your order shipped." }

test("a reply body keeps its reply and its strings", () => {
  assert.deepEqual(
    readReplyBody({
      reply: REPLY,
      status: "open",
      correlation_id: "ref-1",
      turnstile_site_key: "key",
    }),
    {
      reply: REPLY,
      status: "open",
      error: undefined,
      correlation_id: "ref-1",
      turnstile_site_key: "key",
    }
  )
})

test("a reply body drops a reply that is not a shown message", () => {
  assert.equal(readReplyBody({ reply: { id: "msg_1" } }).reply, undefined)
  assert.equal(
    readReplyBody({ reply: { ...REPLY, role: "operator" } }).reply,
    undefined
  )
  assert.deepEqual(readReplyBody(null), {})
  assert.equal(readReplyBody({ error: 42 }).error, undefined)
})

test("a history body is its messages, or null when one is malformed", () => {
  assert.deepEqual(readHistoryBody({ messages: [REPLY], status: "open" }), {
    messages: [REPLY],
    status: "open",
    turnstile_site_key: undefined,
  })
  assert.equal(readHistoryBody({ messages: [REPLY, { id: 1 }] }), null)
  assert.equal(readHistoryBody({}), null)
  assert.equal(readHistoryBody("history"), null)
})
