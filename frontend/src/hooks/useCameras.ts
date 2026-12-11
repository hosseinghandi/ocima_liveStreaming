import { useCallback, useEffect, useRef, useState } from "react"
import { cameraStateUrl, saveOrder, saveView, saveVisibility, startCamera, stopCamera } from "@/services/cameras"
import type { Camera, CameraView } from "@/types"
import { useToast } from "@/components/ui/toast"

const RETRY_MS = 1000

interface CameraSnapshot {
  cameras: Camera[]
  loading: boolean
  error: string | null
  view: CameraView
  order: string[]
  hidden: string[]
}

export function useCameras() {
  const { showError } = useToast()
  const [cameras, setCameras] = useState<Camera[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [startErrors, setStartErrors] = useState<Record<string, string>>({})
  const [view, setView] = useState<CameraView>("grid")
  const [busy, setBusy] = useState<string[]>([])
  const [hidden, setHidden] = useState<string[]>([])
  const [order, setOrder] = useState<string[]>([])
  const [refreshing, setRefreshing] = useState(false)
  const camerasRef = useRef<Camera[]>([])
  const reportedCameraErrors = useRef(new Map<string, string>())
  const reportedError = useRef<string | null>(null)
  const inFlight = useRef(new Set<string>())
  const refreshingRef = useRef(false)
  const orderQueue = useRef<Promise<void>>(Promise.resolve())
  const savedOrder = useRef<string[]>([])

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
      const camera = camerasRef.current.find((item) => item.id === id)
      showError(camera ? `Errore: ${camera.name}` : "Errore telecamera", message)
      return false
    } finally {
      inFlight.current.delete(id)
      setBusy((current) => current.filter((value) => value !== id))
    }
  }, [showError])

  const start = useCallback((id: string) => run(id, () => startCamera(id)), [run])
  const stop = useCallback((id: string) => run(id, () => stopCamera(id)), [run])

  const hide = useCallback(async (id: string) => {
    await run(id, () => saveVisibility(id, true))
  }, [run])

  const show = useCallback(async (id: string) => {
    await run(id, () => saveVisibility(id, false))
  }, [run])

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
    orderQueue.current = orderQueue.current.then(async () => {
      try {
        await saveOrder(ids)
      } catch (reason) {
        setOrder(savedOrder.current)
        showError("Errore di visualizzazione", reason instanceof Error ? reason.message : String(reason))
      }
    })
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
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : String(reason)
      showError("Errore di visualizzazione", message)
    }
  }, [showError])

  useEffect(() => {
    camerasRef.current = cameras
    const current = new Map<string, string>()
    for (const camera of cameras) {
      if (!camera.present || camera.state !== "error" || !camera.error) continue
      current.set(camera.id, camera.error)
      if (reportedCameraErrors.current.get(camera.id) !== camera.error && startErrors[camera.id] !== camera.error) {
        showError(`Errore: ${camera.name}`, camera.error)
      }
    }
    reportedCameraErrors.current = current
  }, [cameras, startErrors, showError])

  useEffect(() => {
    if (error && reportedError.current !== error) showError("Errore di connessione", error)
    reportedError.current = error
  }, [error, showError])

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
          savedOrder.current = snapshot.order
          setOrder(snapshot.order)
          setHidden(snapshot.hidden)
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

  return { cameras: orderedCameras, hidden, busy, loading, error, startErrors, start, stop, hide, show, move, refresh, refreshing, view, changeView }
}
