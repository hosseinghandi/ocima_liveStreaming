import { Camera as CameraIcon, Grid2X2, List } from "lucide-react"
import logo from "@/assets/logo.png"
import { Button } from "@/components/ui/button"
import type { Camera, CameraView } from "@/types"

export function Navbar({ cameras, view, onView }: { cameras: Camera[]; view: CameraView; onView: (view: CameraView) => void }) {
  const connected = cameras.filter((camera) => camera.present).length
  const streaming = cameras.filter((camera) => camera.present && camera.state === "running").length
  return (
    <header className="border-b border-white/10 bg-sidebar">
      <nav aria-label="Navigazione principale" className="mx-auto flex min-h-20 h-20 max-w-[1800px] flex-wrap items-center gap-4 px-4 py-1 text-white sm:px-8">
        <img src={logo} alt="OCIMA" className="w-32" />
        <div className="flex flex-col items-center gap-1" >
        <span className="text-left w-full text-sm font-semibold sm:text-base">
          Live Streaming
        </span>
        <span className="text-xs text-sidebar-muted">
          {connected} connesse · {streaming} in diretta
        </span>
        </div>
        <div className="ml-auto flex flex-row justify-center items-center gap-1" aria-label="Vista telecamere">
          <Button variant="ghost" size="icon-sm" className={view === "grid" ? "bg-white/20 text-white" : "text-white"} aria-label="Vista griglia" aria-pressed={view === "grid"} onClick={() => onView("grid")}><Grid2X2 /></Button>
          <Button variant="ghost" size="icon-sm" className={view === "list" ? "bg-white/20 text-white" : "text-white"} aria-label="Vista elenco" aria-pressed={view === "list"} onClick={() => onView("list")}><List /></Button>
        </div>
      </nav>
    </header>
  )
}
