import { useState } from "react"
import { CameraDialog } from "./CameraDialog"
import { CameraGrid } from "./CameraGrid"
import { useCameras } from "./useCameras"

export function CamerasPage() {
  const { cameras, loading, error, startErrors, start } = useCameras()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const selectedCamera = cameras.find((camera) => camera.id === selectedId)

  return (
    <section className="space-y-4">
      {error && (
        <p className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2 text-sm text-destructive">
          {error}
        </p>
      )}
      <CameraGrid cameras={cameras} loading={loading} startErrors={startErrors} onStart={start} onExpand={setSelectedId} />
      {selectedCamera && <CameraDialog camera={selectedCamera} onClose={() => setSelectedId(null)} />}
    </section>
  )
}
