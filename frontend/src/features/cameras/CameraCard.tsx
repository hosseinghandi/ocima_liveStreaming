import { Expand, RotateCw } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { stateLabels } from "./labels"
import { StreamView } from "./StreamView"
import type { Camera } from "./types"

interface Props {
  camera: Camera
  startError?: string
  onStart: (id: string) => void
  onExpand: (id: string) => void
}

export function CameraCard({ camera, startError, onStart, onExpand }: Props) {
  const failed = camera.state === "error" || !!startError
  return (
    <Card className="gap-4 py-4 shadow-card">
      <CardHeader className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <CardTitle className="truncate text-base">{camera.name}</CardTitle>
          <p className="font-mono text-xs text-ink-muted">S/N {camera.serial_number}</p>
        </div>
        <Badge variant={failed ? "destructive" : "secondary"}>
          {!camera.present ? "Scollegata" : failed ? "Errore" : stateLabels[camera.state]}
        </Badge>
      </CardHeader>
      <CardContent className="space-y-3">
        <button type="button" className="relative block w-full rounded-lg focus-visible:outline-2 focus-visible:outline-primary" onClick={() => onExpand(camera.id)} aria-label={`Ingrandisci ${camera.name}`}>
          <StreamView camera={camera} />
          <Expand className="absolute right-3 top-3 size-5 text-white" aria-hidden="true" />
        </button>
        {startError && <p role="alert" className="text-sm text-destructive">{startError}</p>}
        {failed && camera.present && (
          <Button variant="outline" className="w-full" onClick={() => onStart(camera.id)}>
            <RotateCw /> Riprova
          </Button>
        )}
      </CardContent>
    </Card>
  )
}
