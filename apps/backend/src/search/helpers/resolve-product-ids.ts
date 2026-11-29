import type { RemoteQueryFunction, SearchTypes } from '@medusajs/framework/types'

const RESOLVE_BATCH_SIZE = 200

type Row = Record<string, unknown>

const isRow = (value: unknown): value is Row => typeof value === 'object' && value !== null

const isId = (value: unknown): value is string => typeof value === 'string' && value !== ''

/** The `id` of a row, when it is a row with one. */
const idOf = (value: unknown) => (isRow(value) ? value.id : undefined)

/** The ids of a list of rows, such as a row's `products`. */
const idsOf = (rows: unknown) => (Array.isArray(rows) ? rows.map(idOf) : [])

// Core emits either a single `{ id }` or a batch of them.
function payloadIds(data: unknown): string[] {
  return (Array.isArray(data) ? data : [data]).map(idOf).filter(isId)
}

/**
 * The products behind rows of another entity, read through `query.graph`.
 * Deleted rows are soft-deleted, so they're still readable with `withDeleted`,
 * which is how a deleted variant or category still leads back to its products.
 */
async function relatedProductIds(
  query: RemoteQueryFunction,
  entity: string,
  fields: string[],
  ids: string[],
  pick: (row: Row) => unknown[],
  withDeleted: boolean
): Promise<string[]> {
  const { data } = await query.graph({
    entity,
    fields,
    filters: { id: ids },
    withDeleted,
  })

  return data.filter(isRow).flatMap(pick).filter(isId)
}

/**
 * Deleting a sales channel removes its product links, so the products can no
 * longer be found through `query.graph`. The index still holds the channel on
 * each document, which is what's searched here.
 */
async function productIdsInSalesChannels(
  query: RemoteQueryFunction,
  salesChannelIds: string[]
): Promise<string[]> {
  const ids: string[] = []
  let skip = 0

  while (true) {
    const { search_result: result } = await query.search({
      entity: 'product',
      fields: ['id'],
      filters: { sales_channel_ids: salesChannelIds },
      pagination: { skip, take: RESOLVE_BATCH_SIZE },
    })

    ids.push(...result.hits.map((hit) => hit.id))

    if (result.hits.length < RESOLVE_BATCH_SIZE) {
      return ids
    }

    skip += RESOLVE_BATCH_SIZE
  }
}

/**
 * The products an event affects. A product event carries them directly; an
 * event about a variant, option, tag, category or sales channel is mapped to
 * the products behind it.
 */
export async function resolveProductIds(
  event: { name: string; data: unknown },
  { container: { query } }: SearchTypes.SearchIngestionContext
): Promise<string[]> {
  const ids = payloadIds(event.data)

  if (!ids.length) {
    return []
  }

  const [entity] = event.name.split('.')
  const deleted = event.name.endsWith('.deleted')

  switch (entity) {
    case 'product':
      return ids
    case 'product-variant':
      return relatedProductIds(
        query,
        'product_variant',
        ['product_id'],
        ids,
        (row) => [row.product_id],
        deleted
      )
    // Options are shared between products, so they have no `product_id`.
    case 'product-option':
      return relatedProductIds(
        query,
        'product_option',
        ['products.id'],
        ids,
        (row) => idsOf(row.products),
        deleted
      )
    case 'product-option-value':
      return relatedProductIds(
        query,
        'product_option_value',
        ['option.products.id'],
        ids,
        (row) => (isRow(row.option) ? idsOf(row.option.products) : []),
        deleted
      )
    case 'product-tag':
      return relatedProductIds(
        query,
        'product_tag',
        ['products.id'],
        ids,
        (row) => idsOf(row.products),
        deleted
      )
    case 'product-category':
      return relatedProductIds(
        query,
        'product_category',
        ['products.id'],
        ids,
        (row) => idsOf(row.products),
        deleted
      )
    case 'sales-channel':
      return productIdsInSalesChannels(query, ids)
    default:
      return []
  }
}
