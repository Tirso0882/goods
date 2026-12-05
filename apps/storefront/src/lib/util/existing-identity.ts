// Whether signup failed only because the email already has an auth identity,
// such as an operator's account. The customer can still log in to link a
// customer record, so signup carries on.
//
// Its test runs with `node --test`. No imports, so `node --test` runs it
// without Next.

/**
 * Whether the error is the SDK's answer to registering an email that already
 * has an identity. It's read by its fields, not as the SDK's `FetchError`
 * class: an error that crossed a server action boundary, or came from a second
 * bundled copy of the SDK, is no instance of it.
 */
export function isExistingIdentityError(error: unknown): boolean {
  if (typeof error !== "object" || error === null) return false
  const message = "message" in error ? error.message : undefined
  const statusText = "statusText" in error ? error.statusText : undefined
  return (
    message === "Identity with email already exists" &&
    statusText === "Unauthorized"
  )
}
