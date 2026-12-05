import assert from "node:assert/strict"
import { test } from "node:test"

import { isExistingIdentityError } from "./existing-identity.ts"

const EXISTING_IDENTITY = {
  message: "Identity with email already exists",
  statusText: "Unauthorized",
  status: 401,
}

test("the SDK's error for an email with an identity is an existing identity", () => {
  const error = Object.assign(
    new Error(EXISTING_IDENTITY.message),
    EXISTING_IDENTITY
  )

  const existing = isExistingIdentityError(error)

  assert.equal(existing, true)
})

test("an existing identity error that isn't an Error instance is still one", () => {
  const existing = isExistingIdentityError({ ...EXISTING_IDENTITY })

  assert.equal(existing, true)
})

test("an error with another message is not an existing identity", () => {
  const existing = isExistingIdentityError({
    ...EXISTING_IDENTITY,
    message: "Invalid email or password",
  })

  assert.equal(existing, false)
})

test("an error with another status is not an existing identity", () => {
  const existing = isExistingIdentityError({
    ...EXISTING_IDENTITY,
    statusText: "Bad Request",
  })

  assert.equal(existing, false)
})

test("a thrown value that isn't an object is not an existing identity", () => {
  const existing = isExistingIdentityError(EXISTING_IDENTITY.message)

  assert.equal(existing, false)
})
