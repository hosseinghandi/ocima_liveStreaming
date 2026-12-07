import { useCallback, useEffect, useRef, useState } from "react"
import { listCameras, startCamera } from "./api"
import type { Camera } from "./types"

const POLL_MS = 3000

export function useCameras() {
  const [cameras, setCameras] = useState<Camera[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [startErrors, setStartErrors] = useState<Record<string, string>>({})
  const attempted = useRef(new Set<string>())
  const inFlight = useRef(new Set<string>())
  const previousStates = useRef(new Map<string, Camera["state"]>())
  const previousPresence = useRef(new Map<string, boolean>())

  const start = useCallback(async (id: string) => {
    if (inFlight.current.has(id)) return
    inFlight.current.add(id)
    attempted.current.add(id)
    setStartErrors((errors) => {
      const next = { ...errors }
      delete next[id]
      return next
    })
    try {
      await startCamera(id)
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : String(reason)
      setStartErrors((errors) => ({ ...errors, [id]: message }))
    } finally {
      inFlight.current.delete(id)
    }
  }, [])

  useEffect(() => {
    let active = true
    let timer: ReturnType<typeof setTimeout>
    async function refresh() {
      try {
        const found = await listCameras()
        if (!active) return
        setCameras(found)
        setError(null)
        const presentIds = new Set(found.filter((camera) => camera.present).map((camera) => camera.id))
        for (const id of attempted.current) {
          if (!presentIds.has(id)) attempted.current.delete(id)
        }
        for (const camera of found) {
          const reconnected = camera.present && previousPresence.current.get(camera.id) === false
          if (camera.state === "stopped" && previousStates.current.get(camera.id) === "running") {
            attempted.current.delete(camera.id)
          }
          if (camera.present && !attempted.current.has(camera.id) &&
              (camera.state === "stopped" || (reconnected && camera.state === "error"))) {
            void start(camera.id)
          }
          previousStates.current.set(camera.id, camera.state)
          previousPresence.current.set(camera.id, camera.present)
        }
      } catch (reason) {
        if (active) {
          attempted.current.clear()
          const detail = reason instanceof Error ? reason.message : String(reason)
          setError(`Impossibile aggiornare le telecamere: ${detail}`)
        }
      } finally {
        if (active) {
          setLoading(false)
          timer = setTimeout(refresh, POLL_MS)
        }
      }
    }
    void refresh()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [start])

  return { cameras, loading, error, startErrors, start }
}
