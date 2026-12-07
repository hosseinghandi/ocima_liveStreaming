export async function http<T>(url: string, method = "GET"): Promise<T> {
  const response = await fetch(url, { method })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === "string" ? body.detail : response.statusText)
  }
  return response.json()
}
