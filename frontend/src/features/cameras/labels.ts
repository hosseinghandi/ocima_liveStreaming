import type { CameraState } from "./types"

export const stateLabels: Record<CameraState, string> = {
  stopped: "Ferma",
  starting: "Avvio…",
  running: "In diretta",
  error: "Errore",
}
