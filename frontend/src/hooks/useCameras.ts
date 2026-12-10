import { useCallback, useEffect, useRef, useState } from "react"
import { cameraStateUrl, saveView, startCamera, stopCamera } from "@/services/cameras"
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
  const [busy, setBusy] = useState<string[]>([])
  const [hidden, setHidden] = useState<string[]>([])
  const [order, setOrder] = useState<string[]>([])
  const [refreshing, setRefreshing] = useState(false)
  const inFlight = useRef(new Set<string>())
  const refreshingRef = useRef(false)

  const run = useCallback(async (id: string, operation: () => Promise<unknown>) => {
    if (inFlight.current.has(id)) return false
    inFlight.current.add(id)
    setBusy((current) => [...current, id])
    setStartErrors((errors) => {
      const next = { ...errors }
      delete next[id]
      return next
    })
    try {
      await operation()
      return true
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : String(reason)
      setStartErrors((errors) => ({ ...errors, [id]: message }))
      return false
    } finally {
      inFlight.current.delete(id)
      setBusy((current) => current.filter((value) => value !== id))
    }
  }, [])

  const start = useCallback((id: string) => run(id, () => startCamera(id)), [run])
  const stop = useCallback((id: string) => run(id, () => stopCamera(id)), [run])

  const hide = useCallback(async (id: string) => {
    if (await stop(id)) setHidden((current) => [...current, id])
  }, [stop])

  const show = useCallback(async (id: string) => {
    if (inFlight.current.has(id)) return
    setHidden((current) => current.filter((value) => value !== id))
    await start(id)
  }, [start])

  const present = cameras.filter((camera) => camera.present)
  const orderedCameras = [...present].sort((a, b) => {
    const aIndex = order.indexOf(a.id)
    const bIndex = order.indexOf(b.id)
    return (aIndex < 0 ? order.length : aIndex) - (bIndex < 0 ? order.length : bIndex)
  })

  const move = (id: string, target: number) => {
    const ids = orderedCameras.map((camera) => camera.id)
    const index = ids.indexOf(id)
    if (index < 0 || !Number.isInteger(target) || target < 0 || target >= ids.length) return
    ids.splice(index, 1)
    ids.splice(target, 0, id)
    setOrder(ids)
  }

  const refresh = async () => {
    if (refreshingRef.current) return
    refreshingRef.current = true
    setRefreshing(true)
    try {
      await Promise.all(orderedCameras
        .filter((camera) => !hidden.includes(camera.id) && (camera.state !== "stopped" || startErrors[camera.id]))
        .map((camera) => run(camera.id, async () => {
          await stopCamera(camera.id)
          await startCamera(camera.id)
        })))
    } finally {
      refreshingRef.current = false
      setRefreshing(false)
    }
  }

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

  return { cameras: orderedCameras, hidden, busy, loading, error, startErrors, start, stop, hide, show, move, refresh, refreshing, view, viewError, changeView }
}
