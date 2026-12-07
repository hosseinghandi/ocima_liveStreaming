import { useEffect, useState } from "react"
import { VideoOff } from "lucide-react"
import { frameUrl } from "./api"
import type { Camera } from "./types"

const FRAME_INTERVAL_MS = 200

export function StreamView({ camera, expanded = false }: { camera: Camera; expanded?: boolean }) {
  const [image, setImage] = useState<string | null>(null)
  const [frameError, setFrameError] = useState(false)
  const active = camera.present && camera.state === "running"

  useEffect(() => {
    if (!active) return
    let cancelled = false
    let currentUrl: string | null = null
    let timer: ReturnType<typeof setTimeout>
    const controller = new AbortController()
    async function update() {
      try {
        const response = await fetch(frameUrl(camera.id), { cache: "no-store", signal: controller.signal })
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        const blob = await response.blob()
        if (cancelled) return
        const nextUrl = URL.createObjectURL(blob)
        const oldUrl = currentUrl
        currentUrl = nextUrl
        setImage(nextUrl)
        setFrameError(false)
        if (oldUrl) URL.revokeObjectURL(oldUrl)
      } catch {
        if (!cancelled) setFrameError(true)
      } finally {
        if (!cancelled) timer = setTimeout(update, FRAME_INTERVAL_MS)
      }
    }
    setImage(null)
    setFrameError(false)
    void update()
    return () => {
      cancelled = true
      controller.abort()
      clearTimeout(timer)
      if (currentUrl) URL.revokeObjectURL(currentUrl)
    }
  }, [active, camera.id])

  const size = expanded ? "h-full min-h-0" : "aspect-video"
  if (active && image && !frameError) {
    return <img src={image} alt={`Diretta ${camera.name}`} className={`${size} w-full rounded-lg bg-sidebar object-contain`} />
  }
  return (
    <div className={`flex ${size} w-full flex-col items-center justify-center gap-2 rounded-lg bg-sidebar px-4 text-center text-sm text-sidebar-muted`}>
      <VideoOff className="size-6" />
      {!camera.present ? "Telecamera scollegata" : camera.error ?? (frameError ? "In attesa di un fotogramma" : "In attesa del video")}
    </div>
  )
}
