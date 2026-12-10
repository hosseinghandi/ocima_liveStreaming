import { useEffect, useState } from "react"
import { CameraDialog } from "./CameraDialog"
import { CameraGrid } from "./CameraGrid"
import { CameraSettingsDialog } from "./CameraSettingsDialog"
import { useCameras } from "@/hooks/useCameras"

export function CamerasPage({ state }: { state: ReturnType<typeof useCameras> }) {
  const { cameras, hidden, busy, loading, error, startErrors, start, stop, view, viewError } = state
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [settingsId, setSettingsId] = useState<string | null>(null)
  const visible = cameras.filter((camera) => !hidden.includes(camera.id))
  const selectedCamera = visible.find((camera) => camera.id === selectedId)
  const settingsCamera = visible.find((camera) => camera.id === settingsId)

  useEffect(() => {
    if (selectedId && !selectedCamera) setSelectedId(null)
    if (settingsId && !settingsCamera) setSettingsId(null)
  }, [selectedId, selectedCamera, settingsId, settingsCamera])

  return (
    <section className="space-y-4">
      {error && (
        <p className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2 text-sm text-destructive">
          {error}
        </p>
      )}
      {viewError && <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2 text-sm text-destructive">{viewError}</p>}
      <CameraGrid cameras={visible} loading={loading} startErrors={startErrors} busy={busy} hasHidden={cameras.length > 0 && visible.length === 0} onStart={start} onStop={stop} onExpand={setSelectedId} onSettings={setSettingsId} view={view} />
      {selectedCamera && <CameraDialog camera={selectedCamera} onClose={() => setSelectedId(null)} />}
      {settingsCamera && <CameraSettingsDialog camera={settingsCamera} onClose={() => setSettingsId(null)} />}
    </section>
  )
}
