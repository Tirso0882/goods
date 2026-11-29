import { HttpTypes } from "@medusajs/types"
import { SortOptions } from "@modules/store/components/refinement-list/sort-products"

// A product's cheapest variant price, or Infinity for a product with no variants.
const minPrice = (product: HttpTypes.StoreProduct) => {
  if (!product.variants || product.variants.length === 0) {
    return Infinity
  }
  return Math.min(
    ...product.variants.map(
      (variant) => variant?.calculated_price?.calculated_amount || 0
    )
  )
}

// `new Date(null)` is the epoch, as a product without a creation date sorted before.
const createdAtTime = (product: HttpTypes.StoreProduct) =>
  new Date(product.created_at ?? 0).getTime()

/**
 * Helper function to sort products by price until the store API supports sorting by price
 * @param products
 * @param sortBy
 * @returns products sorted by price
 */
export function sortProducts(
  products: HttpTypes.StoreProduct[],
  sortBy: SortOptions
): HttpTypes.StoreProduct[] {
  if (sortBy === "price_asc" || sortBy === "price_desc") {
    // Precompute the minimum price for each product
    const minPrices = new Map(
      products.map((product) => [product, minPrice(product)])
    )

    // Sort products based on the precomputed minimum prices
    products.sort((a, b) => {
      const diff =
        (minPrices.get(a) ?? Infinity) - (minPrices.get(b) ?? Infinity)
      return sortBy === "price_asc" ? diff : -diff
    })
  }

  if (sortBy === "created_at") {
    products.sort((a, b) => createdAtTime(b) - createdAtTime(a))
  }

  return products
}
