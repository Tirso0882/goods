import {
  createInstantSearchAdapter,
  type MedusaSdkLike,
} from "@medusajs/instantsearch-adapter"
import type { SearchClient } from "instantsearch.js"

import { sdk } from "@lib/config"

export const PRODUCT_INDEX_NAME = "product"

/**
 * The currencies the product index holds prices in, one field set each. Keep
 * in sync with `PRICE_CURRENCIES` in the backend's `src/search/product.ts`.
 */
export const SEARCH_PRICE_CURRENCIES = ["pln", "eur", "usd"]

export type PriceField =
  "min_price" | "max_price" | "original_price" | "on_sale"

/**
 * The indexed currency to read prices in for a region. A region whose currency
 * the index doesn't hold falls back to the first one, so the listing still
 * shows a price rather than none.
 */
export const indexedCurrency = (currencyCode: string) => {
  const code = currencyCode.toLowerCase()
  return SEARCH_PRICE_CURRENCIES.includes(code)
    ? code
    : SEARCH_PRICE_CURRENCIES[0]
}

export const priceAttribute = (field: PriceField, currencyCode: string) =>
  `${field}_${indexedCurrency(currencyCode)}`

// The adapter needs only the SDK's `fetch`, which it calls with a search
// query object as the body. `sdk.client.fetch` is read at call time, so the
// browser's client from `@lib/config` is the one used.
const searchSdk: MedusaSdkLike = {
  client: {
    fetch: (path, init) => {
      const body = init?.body
      if (typeof body !== "object" || body === null) {
        throw new Error(`search request to ${path} has no query`)
      }
      return sdk.client.fetch<unknown>(path, { ...init, body: { ...body } })
    },
  },
}

const adapter = createInstantSearchAdapter({
  sdk: searchSdk,
  path: "/store/search",
  additionalSearchParameters: {
    search_options: {
      match_strategy: "last",
    },
  },
  // Range widgets read `facets_stats`, which the adapter only produces for
  // fields listed here. The price fields are declared with a `stats` facet on
  // the index, which is what makes the stats available at all.
  numericAttributes: SEARCH_PRICE_CURRENCIES.flatMap((currency) => [
    `min_price_${currency}`,
    `max_price_${currency}`,
  ]),
})

/**
 * Shared by the navbar search drawer and the store listing. An empty query
 * searches rather than short-circuiting, which is what the listing needs to
 * show every product before anything is refined.
 */
export const searchClient: SearchClient =
  // eslint-disable-next-line no-restricted-syntax -- the Medusa adapter's SearchClient is its own copy of InstantSearch's wire types, which no longer match instantsearch.js's; the client is the one InstantSearch calls at runtime
  adapter.searchClient as unknown as SearchClient
