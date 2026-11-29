import assert from "node:assert/strict"
import { test } from "node:test"

import { readPendingCustomer } from "./pending-customer.ts"

test("a pending customer cookie reads back as the signup fields", () => {
  const customer = {
    email: "shopper@example.com",
    first_name: "Ada",
    last_name: "Lovelace",
    phone: "",
  }

  assert.deepEqual(readPendingCustomer(JSON.stringify(customer)), customer)
})

test("a cookie that isn't a pending customer reads as none", () => {
  assert.equal(readPendingCustomer(undefined), null)
  assert.equal(readPendingCustomer("not json"), null)
  assert.equal(readPendingCustomer("null"), null)
  assert.equal(readPendingCustomer(JSON.stringify({ first_name: "Ada" })), null)
})

test("a pending customer's field that isn't text is left out", () => {
  const cookie = JSON.stringify({ email: "shopper@example.com", phone: null })

  assert.deepEqual(readPendingCustomer(cookie), {
    email: "shopper@example.com",
    first_name: undefined,
    last_name: undefined,
    phone: undefined,
  })
})
