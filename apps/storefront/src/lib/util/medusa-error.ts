const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null

const text = (value: unknown) => (typeof value === "string" ? value : "")

// The response's body: Medusa's `{ message }`, or the text it answered with.
const responseMessage = (data: unknown) => {
  if (isRecord(data)) {
    return text(data.message) || String(data)
  }
  return String(data)
}

export default function medusaError(error: unknown): never {
  const { response, request, config, message } = isRecord(error) ? error : {}
  if (isRecord(response)) {
    const u = new URL(
      isRecord(config) ? text(config.url) : "",
      isRecord(config) ? text(config.baseURL) : ""
    )
    console.error("Resource:", u.toString())
    console.error("Response data:", response.data)
    console.error("Status code:", response.status)
    console.error("Headers:", response.headers)

    const data = responseMessage(response.data)

    throw new Error(data.charAt(0).toUpperCase() + data.slice(1) + ".")
  } else if (request) {
    throw new Error("No response received: " + String(request))
  } else {
    throw new Error("Error setting up the request: " + String(message))
  }
}
