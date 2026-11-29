import assert from "node:assert/strict"
import { test } from "node:test"

import { readHistoryBody, readReplyBody } from "./chat-body.ts"

const REPLY = { id: "msg_1", role: "agent", content: "Your order shipped." }

test("a reply body keeps its reply and its strings", () => {
  const body = {
    reply: REPLY,
    status: "open",
    correlation_id: "ref-1",
    turnstile_site_key: "key",
  }

  const read = readReplyBody(body)

  assert.deepEqual(read, { ...body, error: undefined })
})

test("a reply body drops a reply that is not a shown message", () => {
  const missingContent = readReplyBody({ reply: { id: "msg_1" } })
  const unknownRole = readReplyBody({ reply: { ...REPLY, role: "operator" } })

  assert.equal(missingContent.reply, undefined)
  assert.equal(unknownRole.reply, undefined)
})

test("a reply body drops a field that is not a string", () => {
  const read = readReplyBody({ reply: REPLY, error: 42 })

  assert.equal(read.error, undefined)
  assert.deepEqual(read.reply, REPLY)
})

test("a reply body that is not an object reads as empty", () => {
  const read = readReplyBody(null)

  assert.deepEqual(read, {})
})

test("a history body is its messages and its status", () => {
  const read = readHistoryBody({ messages: [REPLY], status: "open" })

  assert.deepEqual(read, {
    messages: [REPLY],
    status: "open",
    turnstile_site_key: undefined,
  })
})

test("a history body with a malformed message or no messages is not one", () => {
  assert.equal(readHistoryBody({ messages: [REPLY, { id: 1 }] }), null)
  assert.equal(readHistoryBody({}), null)
  assert.equal(readHistoryBody("history"), null)
})
