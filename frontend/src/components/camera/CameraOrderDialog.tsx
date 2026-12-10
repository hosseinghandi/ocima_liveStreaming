import { useEffect, useRef, useState, type PointerEvent } from "react"
import { Eye, EyeOff, GripVertical } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog"
import { useCameras } from "@/hooks/useCameras"
import { StreamView } from "./StreamView"

export function CameraOrderDialog({ state, onClose }: { state: ReturnType<typeof useCameras>; onClose: () => void }) {
  const { cameras, hidden, busy, startErrors, move, hide, show } = state
  const scrollArea = useRef<HTMLDivElement>(null)
  const grid = useRef<HTMLElement>(null)
  const drag = useRef<{ id: string; pointerId: number; x: number; y: number } | null>(null)
  const animation = useRef<number | null>(null)
  const [dragged, setDragged] = useState<string | null>(null)
  const [target, setTarget] = useState<string | null>(null)
  const [announcement, setAnnouncement] = useState("")

  function targetAt(x: number, y: number) {
    const area = scrollArea.current?.getBoundingClientRect()
    if (!area || !grid.current || x < area.left || x > area.right || y < area.top || y > area.bottom) return null
    const element = document.elementFromPoint(x, y)?.closest<HTMLElement>("[data-camera-id]")
    if (element && grid.current?.contains(element)) return element.dataset.cameraId ?? null
    let nearest: string | null = null
    let distance = Infinity
    for (const card of grid.current?.querySelectorAll<HTMLElement>("[data-camera-id]") ?? []) {
      const rect = card.getBoundingClientRect()
      const dx = Math.max(rect.left - x, 0, x - rect.right)
      const dy = Math.max(rect.top - y, 0, y - rect.bottom)
      const next = dx * dx + dy * dy
      if (next < distance) {
        nearest = card.dataset.cameraId ?? null
        distance = next
      }
    }
    return nearest
  }

  function stopDragging() {
    drag.current = null
    if (animation.current !== null) cancelAnimationFrame(animation.current)
    animation.current = null
    setDragged(null)
    setTarget(null)
  }

  useEffect(() => () => {
    if (animation.current !== null) cancelAnimationFrame(animation.current)
  }, [])

  function startDragging(event: PointerEvent<HTMLButtonElement>, id: string) {
    if (!event.isPrimary || event.button !== 0 || drag.current) return
    event.preventDefault()
    event.currentTarget.setPointerCapture(event.pointerId)
    drag.current = { id, pointerId: event.pointerId, x: event.clientX, y: event.clientY }
    setDragged(id)
    setTarget(id)

    function scrollWhileDragging() {
      const current = drag.current
      const area = scrollArea.current
      if (!current || !area) return
      const bounds = area.getBoundingClientRect()
      if (current.x >= bounds.left && current.x <= bounds.right) {
        if (current.y >= bounds.top && current.y < bounds.top + 48) area.scrollTop -= 12
        if (current.y <= bounds.bottom && current.y > bounds.bottom - 48) area.scrollTop += 12
      }
      setTarget(targetAt(current.x, current.y))
      animation.current = requestAnimationFrame(scrollWhileDragging)
    }

    animation.current = requestAnimationFrame(scrollWhileDragging)
  }

  function updateDragging(event: PointerEvent<HTMLButtonElement>) {
    if (!drag.current || drag.current.pointerId !== event.pointerId) return
    drag.current.x = event.clientX
    drag.current.y = event.clientY
    setTarget(targetAt(event.clientX, event.clientY))
  }

  function finishDragging(event: PointerEvent<HTMLButtonElement>) {
    const current = drag.current
    if (!current || current.pointerId !== event.pointerId) return
    const destination = targetAt(event.clientX, event.clientY)
    const index = cameras.findIndex((camera) => camera.id === destination)
    if (index >= 0) move(current.id, index)
    stopDragging()
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose() }}>
      <DialogContent className="flex max-h-[92vh] w-[min(96vw,72rem)] flex-col overflow-hidden border-border bg-white p-0">
        <header className="border-b border-border px-4 py-2.5 pr-10">
          <DialogTitle className="text-sm font-semibold">Ordine e visibilità telecamere</DialogTitle>
        </header>
        <div ref={scrollArea} className="min-h-0 overflow-y-auto p-3">
          <section ref={grid} aria-label="Elenco telecamere" className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-surface-muted p-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {cameras.length === 0 && <p className="p-2 text-sm text-muted-foreground">Nessuna telecamera connessa.</p>}
            {cameras.map((camera, index) => (
              <div key={camera.id} data-camera-id={camera.id} className={`min-w-0 rounded-md border bg-white p-2 ${dragged === camera.id ? "opacity-50" : ""} ${target === camera.id && dragged !== camera.id ? "border-primary ring-2 ring-primary" : "border-border"}`}>
                <div className="mb-2 flex items-center gap-1">
                  <span className="rounded-full bg-primary-tint px-2 py-0.5 text-xs font-medium text-primary-dark" aria-label={`Posizione ${index + 1}`}>#{index + 1}</span>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    disabled={busy.includes(camera.id)}
                    onClick={() => { if (hidden.includes(camera.id)) void show(camera.id); else void hide(camera.id) }}
                    aria-label={`${hidden.includes(camera.id) ? "Mostra" : "Nascondi"} ${camera.name}`}
                    title={hidden.includes(camera.id) ? "Mostra e riprendi" : "Nascondi e interrompi"}
                  >
                    {hidden.includes(camera.id) ? <EyeOff /> : <Eye />}
                  </Button>
                  <button
                    type="button"
                    className="ml-auto flex touch-none cursor-grab select-none items-center gap-1 rounded px-2 py-1 text-xs text-ink-secondary focus-visible:outline-2 focus-visible:outline-primary active:cursor-grabbing"
                    title="Trascina per riordinare"
                    aria-label={`Riordina ${camera.name}, posizione ${index + 1}`}
                    onPointerDown={(event) => startDragging(event, camera.id)}
                    onPointerMove={updateDragging}
                    onPointerUp={finishDragging}
                    onPointerCancel={stopDragging}
                    onLostPointerCapture={stopDragging}
                    onKeyDown={(event) => {
                      const direction = event.key === "ArrowLeft" || event.key === "ArrowUp" ? -1 : event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : 0
                      if (!direction) return
                      event.preventDefault()
                      const next = index + direction
                      if (next < 0 || next >= cameras.length) return
                      move(camera.id, next)
                      setAnnouncement(`${camera.name}: posizione ${next + 1}`)
                    }}
                  >
                    <GripVertical className="size-5  hover:cursor-grab" />
                  </button>
                </div>
                <div className="min-w-0">
                  <StreamView camera={camera} />
                  {startErrors[camera.id] && <p role="alert" className="text-xs text-destructive">{startErrors[camera.id]}</p>}
                </div>
              </div>
            ))}
          </section>
        </div>
        { announcement &&<footer className="flex items-center justify-between gap-3 border-t border-border px-4 py-2">
          <span className="sr-only" aria-live="polite">{announcement}</span>
        </footer>}
      </DialogContent>
    </Dialog>
  )
}
