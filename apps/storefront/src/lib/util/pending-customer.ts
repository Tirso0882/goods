// The signup fields kept in a cookie until the customer record is created.
// The cookie is the storefront's own, but it comes back from the browser, so
// it's read here before it's trusted.
//
// Its test runs with `node --test`. No imports, so `node --test` runs it
// without Next.

export type PendingCustomer = {
  email: string
  first_name?: string
  last_name?: string
  phone?: string
}

// A field that isn't text, such as an empty phone stored as null, is left out.
const optionalText = (value: unknown) =>
  typeof value === "string" ? value : undefined

/** The cookie's value as the pending customer, or null if it isn't one. */
export function readPendingCustomer(
  value: string | undefined
): PendingCustomer | null {
  if (!value) return null
  let body: unknown
  try {
    body = JSON.parse(value)
  } catch {
    return null
  }
  if (!body || typeof body !== "object") return null
  const email = "email" in body ? body.email : undefined
  if (typeof email !== "string") return null
  return {
    email,
    first_name: optionalText(
      "first_name" in body ? body.first_name : undefined
    ),
    last_name: optionalText("last_name" in body ? body.last_name : undefined),
    phone: optionalText("phone" in body ? body.phone : undefined),
  }
}
