import { CameraCard } from "./CameraCard"
import type { Camera } from "./types"

interface Props {
  cameras: Camera[]
  onStart: (id: string) => void
  onExpand: (id: string) => void
  startErrors: Record<string, string>
  loading: boolean
}

export function CameraGrid({ cameras, onStart, onExpand, startErrors, loading }: Props) {
  if (cameras.length === 0) {
    return <p className="py-16 text-center text-ink-secondary">{loading ? "Ricerca telecamere..." : "Nessuna telecamera trovata."}</p>
  }

  return (
    <div className="grid gap-4 md:grid-cols-3 2xl:grid-cols-3">
      {cameras.map((camera) => (
        <CameraCard key={camera.id} camera={camera} startError={startErrors[camera.id]} onStart={onStart} onExpand={onExpand} />
      ))}
    </div>
  )
}
