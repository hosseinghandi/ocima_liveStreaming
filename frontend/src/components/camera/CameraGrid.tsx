import { Loader2 } from "lucide-react"
import { CameraCard } from "./CameraCard"
import type { Camera, CameraView } from "@/types"

interface Props {
  cameras: Camera[]
  onStart: (id: string) => void
  onStop: (id: string) => void
  onExpand: (id: string) => void
  onSettings: (id: string) => void
  startErrors: Record<string, string>
  busy: string[]
  hasHidden: boolean
  loading: boolean
  view: CameraView
}

export function CameraGrid({ cameras, onStart, onStop, onExpand, onSettings, startErrors, busy, hasHidden, loading, view }: Props) {
  if (cameras.length === 0) {
    return (
      <p className="flex items-center justify-center gap-2 py-16 text-ink-secondary">
        {loading && <Loader2 className="size-4 animate-spin" />}
        {loading ? "Ricerca telecamere..." : hasHidden ? "Tutte le telecamere sono nascoste." : "Nessuna telecamera trovata."}
      </p>
    )
  }

  return (
    <div className={view === "grid" ? "grid gap-3 sm:grid-cols-2 xl:grid-cols-3" : "grid gap-3 md:grid-cols-2"}>
      {cameras.map((camera) => (
        <CameraCard key={camera.id} camera={camera} startError={startErrors[camera.id]} busy={busy.includes(camera.id)} onStart={onStart} onStop={onStop} onExpand={onExpand} onSettings={onSettings} />
      ))}
    </div>
  )
}
