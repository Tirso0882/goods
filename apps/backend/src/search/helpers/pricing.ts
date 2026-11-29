import type { SearchTypes } from '@medusajs/framework/types'
import { QueryContext, search } from '@medusajs/framework/utils'

/**
 * The currencies the index holds prices in. Each gets its own set of price
 * fields, so filtering and sorting work per currency. Adding one is a schema
 * change: run `medusa db:migrate` (or `db:migrate:search`) to build the new
 * index version, then restart so it is filled. Keep in sync with the
 * storefront's `SEARCH_PRICE_CURRENCIES`.
 */
export const PRICE_CURRENCIES = ['pln', 'eur', 'usd'] as const

export type PriceCurrency = (typeof PRICE_CURRENCIES)[number]

// Read once per currency, since the Pricing Module calculates for a single
// currency per query.
const PRICE_GRAPH_FIELDS = [
  'id',
  'variants.calculated_price.calculated_amount',
  'variants.calculated_price.original_amount',
]

const pricingContext = (currency: PriceCurrency) => ({
  variants: {
    calculated_price: QueryContext({ currency_code: currency }),
  },
})

type PricedVariant = {
  calculated_price?: {
    calculated_amount?: number | null
    original_amount?: number | null
  } | null
  [key: string]: unknown
} | null

/** A product's priced variants per currency, as `loadPricing` reads them. */
export type ProductPricingRows = Partial<Record<PriceCurrency, PricedVariant[] | null>>

type PriceFieldName = `${'min_price' | 'max_price' | 'original_price'}_${PriceCurrency}`
type OnSaleFieldName = `on_sale_${PriceCurrency}`

export type ProductPricing = { [K in PriceFieldName]?: number | null } & {
  [K in OnSaleFieldName]?: boolean | null
}

type PriceFields = {
  [K in PriceFieldName]: ReturnType<typeof search.float>
} & { [K in OnSaleFieldName]: ReturnType<typeof search.boolean> }

const minOrMaxPriceField = () =>
  search
    .float()
    .filterable()
    .sortable()
    .facetable({ types: ['stats'] })
    .retrievable()
const originalPriceField = () => search.float().retrievable()
const onSaleField = () => search.boolean().filterable().facetable().retrievable()

/**
 * The per-currency price fields, to spread into the index schema. Typed as
 * `PriceFields`, so a currency added above fails to compile until it has its fields.
 */
export const priceFields: PriceFields = {
  min_price_pln: minOrMaxPriceField(),
  max_price_pln: minOrMaxPriceField(),
  original_price_pln: originalPriceField(),
  on_sale_pln: onSaleField(),
  min_price_eur: minOrMaxPriceField(),
  max_price_eur: minOrMaxPriceField(),
  original_price_eur: originalPriceField(),
  on_sale_eur: onSaleField(),
  min_price_usd: minOrMaxPriceField(),
  max_price_usd: minOrMaxPriceField(),
  original_price_usd: originalPriceField(),
  on_sale_usd: onSaleField(),
}

/**
 * One currency's price fields: the cheapest variant's calculated and original
 * price, and the most expensive variant's as the max. Picking one variant for
 * the pair keeps the discount describing a real product rather than mixing
 * two variants' amounts. A product without a price in the currency writes
 * nothing, so it drops out of that currency's price filter and sort.
 */
function toPricing(
  currency: PriceCurrency,
  variants: PricedVariant[] | null | undefined
): ProductPricing {
  let cheapest: { calculated: number; original: number } | undefined
  let maxPrice: number | undefined

  for (const variant of variants ?? []) {
    const price = variant?.calculated_price
    const calculated = price?.calculated_amount

    if (typeof calculated !== 'number') {
      continue
    }

    const original = typeof price?.original_amount === 'number' ? price.original_amount : calculated

    if (maxPrice === undefined || calculated > maxPrice) {
      maxPrice = calculated
    }

    if (!cheapest || calculated < cheapest.calculated) {
      cheapest = { calculated, original }
    }
  }

  if (!cheapest) {
    return {}
  }

  const pricing: ProductPricing = {}
  pricing[`min_price_${currency}` as const] = cheapest.calculated
  pricing[`max_price_${currency}` as const] = maxPrice ?? cheapest.calculated
  pricing[`original_price_${currency}` as const] = cheapest.original
  // Written even when false: "not on sale" is a real facet bucket, unlike a
  // missing value.
  pricing[`on_sale_${currency}` as const] = cheapest.original > cheapest.calculated
  return pricing
}

/** Every currency's price fields for one product. */
export function toProductPricing(pricingRows: ProductPricingRows | undefined): ProductPricing {
  return Object.assign(
    {},
    ...PRICE_CURRENCIES.map((currency) => toPricing(currency, pricingRows?.[currency]))
  )
}

/**
 * The priced variants of the given products, per currency: one `query.graph`
 * read per currency, however many products there are.
 */
export async function loadPricing(
  ids: string[],
  { container }: SearchTypes.SearchIngestionContext
): Promise<Map<string, ProductPricingRows>> {
  const pricing = new Map<string, ProductPricingRows>()

  if (!ids.length) {
    return pricing
  }

  await Promise.all(
    PRICE_CURRENCIES.map(async (currency) => {
      const { data } = await container.query.graph({
        entity: 'product',
        fields: PRICE_GRAPH_FIELDS,
        filters: { id: ids },
        context: pricingContext(currency),
      })

      for (const product of data) {
        const rows = pricing.get(product.id) ?? {}
        rows[currency] = product.variants
        pricing.set(product.id, rows)
      }
    })
  )

  return pricing
}
