import assert from "node:assert/strict"
import { test } from "node:test"

import { readStoreConfig } from "./backend-env.ts"

test("the store config the server serves reads back as itself", () => {
  const config = {
    backendUrl: "http://localhost:9000",
    publishableKey: "pk_test_0123456789abcdef",
    stripeKey: null,
    stripeAccount: null,
  }

  assert.deepEqual(readStoreConfig(config), config)
})

test("a body without a backend URL is not a store config", () => {
  assert.equal(readStoreConfig(null), null)
  assert.equal(readStoreConfig({ publishableKey: "pk_test_0123" }), null)
})
