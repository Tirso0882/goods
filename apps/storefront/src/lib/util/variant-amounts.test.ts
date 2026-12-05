import assert from "node:assert/strict"
import { test } from "node:test"

import { variantAmounts } from "./variant-amounts.ts"

test("a discounted variant shows its calculated and original amounts", () => {
  const amounts = variantAmounts({
    calculated_amount: 80,
    original_amount: 100,
  })

  assert.deepEqual(amounts, { calculated: 80, original: 100 })
})

test("a variant with no original amount shows its calculated amount with no discount", () => {
  const amounts = variantAmounts({
    calculated_amount: 80,
    original_amount: null,
  })

  assert.deepEqual(amounts, { calculated: 80, original: 80 })
})

test("a variant with no calculated amount shows no price", () => {
  const amounts = variantAmounts({
    calculated_amount: null,
    original_amount: 100,
  })

  assert.equal(amounts, null)
})
