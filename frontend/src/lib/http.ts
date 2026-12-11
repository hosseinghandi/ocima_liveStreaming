export async function http<T>(url: string, method = "GET", data?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, {
      method,
      ...(data === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
    })
  } catch (error) {
    console.error("Richiesta al servizio non riuscita.", error)
    throw new Error("Impossibile contattare il servizio. Verificare la connessione e riprovare.")
  }
  if (!response.ok) {
    let detail: unknown
    try {
      const body: unknown = await response.json()
      if (body && typeof body === "object" && "detail" in body) detail = body.detail
    } catch (error) {
      console.error("Risposta di errore non valida.", error)
    }
    throw new Error(typeof detail === "string" ? detail : `La richiesta non è riuscita (codice ${response.status}).`)
  }
  return response.json()
}
