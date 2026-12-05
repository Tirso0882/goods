// The amounts a variant's price shows: what the shopper pays, and what it cost
// before a discount.
//
// Its test runs with `node --test`. No imports, so `node --test` runs it
// without Next.

export type VariantAmounts = { calculated: number; original: number }

type PriceAmounts = {
  calculated_amount: number | null
  original_amount: number | null
}

/**
 * A variant's calculated and original amounts, or null when it has no
 * calculated amount to show. Without an original amount the price shows as
 * the calculated one, with no discount.
 */
export function variantAmounts(
  price: PriceAmounts | null | undefined
): VariantAmounts | null {
  if (!price?.calculated_amount) {
    return null
  }
  return {
    calculated: price.calculated_amount,
    original: price.original_amount ?? price.calculated_amount,
  }
}
