import assert from "node:assert/strict"
import { test } from "node:test"

import { readAgentTurn, readCaseMessages } from "./agent-answers.ts"

const CASE_ID = "3f0c5b1e-8a2d-4c6e-9b7a-1d2e3f4a5b6c"

const reply = {
  id: "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d",
  role: "agent",
  content: "Your order shipped yesterday.",
  created_at: "2026-11-29T10:00:00Z",
}

test("the agent's answer to a turn reads as the turn", () => {
  const body = { case_id: CASE_ID, reply, status: "open" }

  assert.deepEqual(readAgentTurn(body), body)
})

test("an answer to a turn without a usable reply or status is not a turn", () => {
  assert.equal(readAgentTurn(null), null)
  assert.equal(readAgentTurn({ case_id: CASE_ID, status: "open" }), null)
  assert.equal(
    readAgentTurn({ case_id: CASE_ID, reply, status: "closed" }),
    null
  )
  assert.equal(
    readAgentTurn({
      case_id: CASE_ID,
      reply: { ...reply, role: "operator" },
      status: "open",
    }),
    null
  )
})

test("a support case's conversation reads as its messages and status", () => {
  const shopperMessage = { ...reply, role: "shopper", content: "Where is it?" }
  const body = {
    case_id: CASE_ID,
    status: "handed_off",
    messages: [shopperMessage, reply],
  }

  assert.deepEqual(readCaseMessages(body), body)
})

test("a conversation with a message that isn't one is not a conversation", () => {
  assert.equal(
    readCaseMessages({
      case_id: CASE_ID,
      status: "open",
      messages: [reply, { id: 1 }],
    }),
    null
  )
  assert.equal(readCaseMessages({ case_id: CASE_ID, status: "open" }), null)
})
