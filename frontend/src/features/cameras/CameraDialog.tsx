import { useEffect, useRef } from "react"
import { X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { StreamView } from "./StreamView"
import type { Camera } from "./types"

export function CameraDialog({ camera, onClose }: { camera: Camera; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  return (
    <dialog ref={dialog} onClose={onClose} aria-label={`Vista ingrandita ${camera.name}`} className="fixed inset-0 m-0 h-dvh max-h-none w-screen max-w-none bg-sidebar p-0 text-white backdrop:bg-black/70">
      <div className="flex h-full flex-col p-4 sm:p-6">
        <div className="mb-4 flex items-center justify-between gap-4">
          <div className="min-w-0">
            <h2 className="truncate text-lg font-semibold">{camera.name}</h2>
            <p className="text-xs text-sidebar-muted">S/N {camera.serial_number}</p>
          </div>
          <Button variant="outline" className="text-ink" onClick={() => dialog.current?.close()} aria-label="Chiudi vista ingrandita">
            <X /> Chiudi
          </Button>
        </div>
        <div className="min-h-0 flex-1">
          <StreamView camera={camera} expanded />
        </div>
      </div>
    </dialog>
  )
}
