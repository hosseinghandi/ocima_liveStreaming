import { Activity, CircleAlert, Clock3, Expand, Loader2, Monitor, Pause, Play, RotateCw, Settings } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { stateLabels } from "@/labels"
import { StreamView } from "./StreamView"
import type { Camera } from "@/types"

interface Props {
  camera: Camera
  startError?: string
  busy: boolean
  onStart: (id: string) => void
  onStop: (id: string) => void
  onExpand: (id: string) => void
  onSettings: (id: string) => void
}

export function CameraCard({ camera, startError, busy, onStart, onStop, onExpand, onSettings }: Props) {
  const failed = camera.state === "error" || !!startError
  return (
    <Card className="gap-2 py-2 shadow-card">
      <CardHeader className="flex flex-row flex-wrap items-center gap-x-2 gap-y-1 px-3">
        <Badge variant={failed ? "destructive" : "secondary"}>
          {camera.present && !failed && camera.state === "starting" && <Loader2 className="animate-spin" />}
          {!camera.present ? "Scollegata" : failed ? "Errore" : stateLabels[camera.state]}
        </Badge>
        {failed && camera.present && (
          <Button variant="ghost" size="xs" disabled={busy} onClick={() => onStart(camera.id)}>
            <RotateCw /> Riprova
          </Button>
        )}
        
        {camera.metrics && camera.present && camera.state === "running" && (
          <div className="flex flex-wrap gap-x-2 text-xs text-ink-secondary">
            <span className="inline-flex items-center gap-1" title="Fotogrammi acquisiti ed elaborati al secondo"><Clock3 className="size-3" />{camera.metrics.fps} FPS elaborati</span>
                        {camera.metrics.mbps !== null && <span className="inline-flex items-center gap-1" title="Banda di rete utilizzata dalla telecamera"><Activity className="size-3" />{camera.metrics.mbps.toFixed(1)} Mbps</span>}
          </div>
        )}
        <div className="ml-auto flex items-center gap-1">
            {!failed && camera.state === "stopped" && (
          <Button variant="ghost" size="xs" disabled={busy} onClick={() => onStart(camera.id)}>
            <Play /> 
          </Button>
        )}
        {(camera.state === "running" || camera.state === "starting") && (
          <Button variant="ghost" size="xs" disabled={busy} 
          onClick={() => onStop(camera.id)}>
            <Pause />
          </Button>
        )}
          <div className="group relative">
            <Button variant="ghost" size="icon-sm" aria-label="Informazioni telecamera" aria-describedby={`info-${camera.id}`}><CircleAlert /></Button>
            <div id={`info-${camera.id}`} role="tooltip" className="invisible absolute right-0 top-full z-20 w-56 rounded-md bg-sidebar p-3 text-xs text-white shadow-lg group-hover:visible group-focus-within:visible">
              <p>{camera.name}</p>
              <p>Modello: {camera.model}</p>
              <p>Seriale: {camera.serial_number}</p>
              <span className="inline-flex items-center gap-1">
                <Monitor className="size-3" />
                {
                  camera.metrics && camera.present && camera.state === "running" &&
                  `${camera.metrics.width} × ${camera.metrics.height}`
                }
              </span>
              {camera.metrics && camera.present && camera.state === "running" && camera.metrics.frames_received !== null && (
                <>
                  <p>Fotogrammi ricevuti: {camera.metrics.frames_received}</p>
                  <p>Fotogrammi persi: {camera.metrics.frames_lost ?? "—"}</p>
                </>
              )}
            </div>
          </div>
          <Button variant="ghost" size="icon-sm" aria-label={`Impostazioni ${camera.name}`} disabled={!camera.present || camera.state !== "running"} onClick={() => onSettings(camera.id)}><Settings /></Button>
        </div>
        {camera.warning && <p role="status" className="basis-full text-xs text-ink-secondary">{camera.warning}</p>}
      </CardHeader>
      <CardContent className="px-3">
        <button type="button" className="relative block w-full rounded-lg focus-visible:outline-2 focus-visible:outline-primary" onClick={() => onExpand(camera.id)} aria-label={`Ingrandisci ${camera.name}`}>
          <StreamView camera={camera} />
          <Expand className="absolute right-3 top-3 size-5 text-white" aria-hidden="true" />
        </button>
      </CardContent>
    </Card>
  )
}
