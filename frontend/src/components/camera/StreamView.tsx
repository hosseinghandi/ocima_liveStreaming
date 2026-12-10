import { useEffect, useRef, useState } from "react"
import { Loader2, VideoOff } from "lucide-react"
import { liveUrl } from "@/services/cameras"
import type { Camera } from "@/types"

const RETRY_MS = 500

export function StreamView({ camera, expanded = false }: { camera: Camera; expanded?: boolean }) {
  const image = useRef<HTMLImageElement>(null)
  const [hasFrame, setHasFrame] = useState(false)
  const [frameError, setFrameError] = useState(false)
  const active = camera.present && camera.state === "running"

  useEffect(() => {
    if (!active) return
    const target = image.current
    if (!target) return
    const element: HTMLImageElement = target
    let cancelled = false
    let currentUrl: string | null = null
    let pendingUrl: string | null = null
    let timer: ReturnType<typeof setTimeout>
    let socket: WebSocket

    function connect() {
      socket = new WebSocket(liveUrl(camera.id))
      socket.onmessage = (event) => {
        if (!(event.data instanceof Blob) || pendingUrl) {
          console.error("Invalid camera frame received.")
          socket.close()
          return
        }
        pendingUrl = URL.createObjectURL(event.data)
        element.src = pendingUrl
      }
      element.onload = () => {
        if (!pendingUrl || cancelled) return
        if (currentUrl) URL.revokeObjectURL(currentUrl)
        currentUrl = pendingUrl
        pendingUrl = null
        setHasFrame(true)
        setFrameError(false)
        if (socket.readyState === WebSocket.OPEN) socket.send("ready")
      }
      element.onerror = () => {
        if (!cancelled) console.error("Could not decode camera frame.")
        socket.close()
      }
      socket.onerror = () => {
        if (!cancelled) console.error("Camera WebSocket connection failed.")
      }
      socket.onclose = () => {
        if (cancelled) return
        if (pendingUrl) {
          URL.revokeObjectURL(pendingUrl)
          pendingUrl = null
        }
        setFrameError(true)
        timer = setTimeout(connect, RETRY_MS)
      }
    }
    setHasFrame(false)
    setFrameError(false)
    connect()
    return () => {
      cancelled = true
      clearTimeout(timer)
      socket.close()
      element.onload = null
      element.onerror = null
      element.removeAttribute("src")
      if (pendingUrl) URL.revokeObjectURL(pendingUrl)
      if (currentUrl) URL.revokeObjectURL(currentUrl)
    }
  }, [active, camera.id])

  const size = expanded ? "h-full min-h-0" : "aspect-video"
  return (
    <>
      <img ref={image} alt={`Diretta ${camera.name}`} className={`${active && hasFrame && !frameError ? "" : "hidden"} ${size} w-full rounded-lg bg-sidebar object-contain`} />
      {(!active || !hasFrame || frameError) && (
        <div className={`flex ${size} w-full flex-col items-center justify-center gap-2 rounded-lg bg-sidebar px-4 text-center text-sm text-sidebar-muted`}>
          {camera.present && camera.state !== "stopped" && camera.state !== "error" && !camera.error ? <Loader2 className="size-6 animate-spin" /> : <VideoOff className="size-6" />}
          {!camera.present ? "Telecamera scollegata" : camera.state === "stopped" ? "Acquisizione in pausa" : camera.error ?? (camera.state === "error" ? "Errore telecamera" : frameError ? "In attesa di un fotogramma" : "In attesa del video")}
        </div>
      )}
    </>
  )
}
