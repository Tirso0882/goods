import { HttpTypes } from "@medusajs/types"
import { getPercentageDiff } from "./get-percentage-diff"
import { convertToLocale } from "./money"
import { variantAmounts } from "./variant-amounts"

export const getPricesForVariant = (variant: HttpTypes.StoreProductVariant) => {
  const price = variant?.calculated_price
  const amounts = variantAmounts(price)
  if (!price || !amounts) {
    return null
  }

  const { calculated: calculated_amount, original: original_amount } = amounts
  // Without a currency the amounts show as plain numbers.
  const currency_code = price.currency_code ?? ""

  return {
    calculated_price_number: calculated_amount,
    calculated_price: convertToLocale({
      amount: calculated_amount,
      currency_code,
    }),
    original_price_number: original_amount,
    original_price: convertToLocale({
      amount: original_amount,
      currency_code,
    }),
    currency_code,
    // A price from no price list has no type.
    price_type: price.calculated_price?.price_list_type ?? "",
    percentage_diff: getPercentageDiff(original_amount, calculated_amount),
  }
}

export function getProductPrice({
  product,
  variantId,
}: {
  product: HttpTypes.StoreProduct
  variantId?: string
}) {
  if (!product || !product.id) {
    throw new Error("No product provided")
  }

  const cheapestPrice = () => {
    if (!product || !product.variants?.length) {
      return null
    }

    const cheapestVariant = product.variants
      .filter((v) => !!v.calculated_price)
      .sort((a, b) => {
        return (
          (a.calculated_price?.calculated_amount ?? 0) -
          (b.calculated_price?.calculated_amount ?? 0)
        )
      })[0]

    return getPricesForVariant(cheapestVariant)
  }

  const variantPrice = () => {
    if (!product || !variantId) {
      return null
    }

    const variant = product.variants?.find(
      (v) => v.id === variantId || v.sku === variantId
    )

    if (!variant) {
      return null
    }

    return getPricesForVariant(variant)
  }

  return {
    product,
    cheapestPrice: cheapestPrice(),
    variantPrice: variantPrice(),
  }
}
