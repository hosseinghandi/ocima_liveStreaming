import { useState } from "react"
import { Grid2X2, List, RefreshCw, SlidersHorizontal } from "lucide-react"
import logo from "@/assets/logo.png"
import { CameraOrderDialog } from "@/components/camera/CameraOrderDialog"
import { Button } from "@/components/ui/button"
import { useCameras } from "@/hooks/useCameras"

export function Navbar({ state }: { state: ReturnType<typeof useCameras> }) {
  const { cameras, hidden, busy, view, changeView, refresh, refreshing } = state
  const [orderOpen, setOrderOpen] = useState(false)
  const connected = cameras.filter((camera) => camera.present).length
  const streaming = cameras.filter((camera) => camera.present && camera.state === "running").length
  const hiddenCount = cameras.filter((camera) => camera.present && hidden.includes(camera.id)).length
  const totalMbps = cameras.reduce((sum, camera) => camera.present && camera.state === "running" ? sum + (camera.metrics?.mbps ?? 0) : sum, 0)
  return (
    <header className="border-b border-white/10 bg-sidebar">
      <nav aria-label="Navigazione principale" className="mx-auto flex min-h-20 max-w-[1800px] flex-wrap items-center gap-4 px-4 py-1 text-white sm:px-8">
        <img src={logo} alt="OCIMA" className="w-32" />
        <div className="flex flex-col items-center gap-1" >
        <span className="text-left w-full text-sm font-semibold sm:text-base">
          Live Streaming
        </span>
        <span className="text-xs text-sidebar-muted">
          {`${connected} connesse · 
          ${streaming} in diretta${streaming > 0 ? `  ${hiddenCount > 0 ? `  ${hiddenCount}- nascoste` : ""}
          ${" - banda totale: " + totalMbps.toFixed(1)}  Mbps ` : ""}`}
        </span>
        </div>
        <div className="ml-auto flex flex-row justify-center items-center gap-1" aria-label="Vista telecamere">
          <Button variant="ghost" size="sm" className="text-white" disabled={refreshing || busy.length > 0} onClick={refresh} title="Riavvia le telecamere attive; quelle in pausa restano ferme">
            <RefreshCw className={refreshing ? "animate-spin" : ""} /> Aggiorna
          </Button>
          <Button variant="ghost" size="sm" className="text-white" onClick={() => setOrderOpen(true)}>
            <SlidersHorizontal /> Gestisci telecamere
          </Button>
          <Button variant="ghost" size="icon-sm" className={view === "grid" ? "bg-white/20 text-white" : "text-white"} aria-label="Vista griglia" aria-pressed={view === "grid"} onClick={() => changeView("grid")}><Grid2X2 /></Button>
          <Button variant="ghost" size="icon-sm" className={view === "list" ? "bg-white/20 text-white" : "text-white"} aria-label="Vista elenco" aria-pressed={view === "list"} onClick={() => changeView("list")}><List /></Button>
        </div>
      </nav>
      {orderOpen && <CameraOrderDialog state={state} onClose={() => setOrderOpen(false)} />}
    </header>
  )
}
