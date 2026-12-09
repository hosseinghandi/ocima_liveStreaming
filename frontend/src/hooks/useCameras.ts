import { useCallback, useEffect, useRef, useState } from "react"
import { cameraStateUrl, saveView, startCamera } from "@/services/cameras"
import type { Camera, CameraView } from "@/types"

const RETRY_MS = 1000

interface CameraSnapshot {
  cameras: Camera[]
  loading: boolean
  error: string | null
  view: CameraView
}

export function useCameras() {
  const [cameras, setCameras] = useState<Camera[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [startErrors, setStartErrors] = useState<Record<string, string>>({})
  const [view, setView] = useState<CameraView>("grid")
  const [viewError, setViewError] = useState<string | null>(null)
  const inFlight = useRef(new Set<string>())

  const start = useCallback(async (id: string) => {
    if (inFlight.current.has(id)) return
    inFlight.current.add(id)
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

  const changeView = useCallback(async (next: CameraView) => {
    try {
      await saveView(next)
      setViewError(null)
    } catch (reason) {
      setViewError(reason instanceof Error ? reason.message : String(reason))
    }
  }, [])

  useEffect(() => {
    let active = true
    let timer: ReturnType<typeof setTimeout>
    let socket: WebSocket

    function connect() {
      socket = new WebSocket(cameraStateUrl())
      socket.onmessage = (event) => {
        try {
          const snapshot: CameraSnapshot = JSON.parse(event.data)
          setCameras(snapshot.cameras)
          setLoading(snapshot.loading)
          setError(snapshot.error)
          setView(snapshot.view)
          setStartErrors((errors) => {
            const resolved = snapshot.cameras.filter((camera) => camera.state === "running" && errors[camera.id])
            if (resolved.length === 0) return errors
            const next = { ...errors }
            for (const camera of resolved) delete next[camera.id]
            return next
          })
        } catch (reason) {
          console.error("Invalid camera state update.", reason)
          socket.close()
        }
      }
      socket.onerror = () => {
        if (active) console.error("Camera state connection failed.")
      }
      socket.onclose = () => {
        if (!active) return
        setLoading(false)
        setError("Connessione alle telecamere interrotta. Riconnessione in corso.")
        timer = setTimeout(connect, RETRY_MS)
      }
    }

    connect()
    return () => {
      active = false
      clearTimeout(timer)
      socket.close()
    }
  }, [])

  return { cameras, loading, error, startErrors, start, view, viewError, changeView }
}
