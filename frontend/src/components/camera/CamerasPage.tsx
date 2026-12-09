import { useState } from "react"
import { CameraDialog } from "./CameraDialog"
import { CameraGrid } from "./CameraGrid"
import { CameraSettingsDialog } from "./CameraSettingsDialog"
import { useCameras } from "@/hooks/useCameras"

export function CamerasPage({ state }: { state: ReturnType<typeof useCameras> }) {
  const { cameras, loading, error, startErrors, start, view, viewError } = state
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [settingsId, setSettingsId] = useState<string | null>(null)
  const selectedCamera = cameras.find((camera) => camera.id === selectedId)
  const settingsCamera = cameras.find((camera) => camera.id === settingsId)

  return (
    <section className="space-y-4">
      {error && (
        <p className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2 text-sm text-destructive">
          {error}
        </p>
      )}
      {viewError && <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2 text-sm text-destructive">{viewError}</p>}
      <CameraGrid cameras={cameras} loading={loading} startErrors={startErrors} onStart={start} onExpand={setSelectedId} onSettings={setSettingsId} view={view} />
      {selectedCamera && <CameraDialog camera={selectedCamera} onClose={() => setSelectedId(null)} />}
      {settingsCamera && <CameraSettingsDialog camera={settingsCamera} onClose={() => setSettingsId(null)} />}
    </section>
  )
}
