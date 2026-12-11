import { http } from "@/lib/http"
import type { CameraChanges, CameraSettings, CameraView } from "@/types"

const base = "/api/cameras"

export type WhiteBalanceSnapshot = { selector: string; ratios: Record<string, number> }
export const startCamera = (id: string) => http(`${base}/${id}/start`, "POST")
export const stopCamera = (id: string) => http(`${base}/${id}/stop`, "POST")
export const readSettings = (id: string) => http<CameraSettings>(`${base}/${id}/settings`)
export const applySettings = (id: string, changes: CameraChanges, persist = true) => http<{ settings: CameraSettings; warning: string | null }>(`${base}/${id}/settings${persist ? "" : "/preview"}`, "POST", { changes })
export const resetSettings = (id: string) => http<{ settings: CameraSettings; warning: string | null }>(`${base}/${id}/settings/reset`, "POST")
export const readWhiteBalance = (id: string) => http<WhiteBalanceSnapshot>(`${base}/${id}/white-balance/capture`, "POST")
export const restoreWhiteBalance = (id: string, snapshot: WhiteBalanceSnapshot) => http<CameraSettings>(`${base}/${id}/white-balance`, "POST", snapshot)
export const saveView = (view: CameraView) => http(`${base}/view`, "PUT", { view })
export const saveOrder = (cameras: string[]) => http(`${base}/order`, "PUT", { cameras })
export const saveVisibility = (id: string, hidden: boolean) => http(`${base}/${id}/visibility`, "PUT", { hidden })
const websocketUrl = (path: string) => {
  const url = new URL(path, window.location.href)
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:"
  return url.href
}
export const cameraStateUrl = () => websocketUrl(`${base}/state`)
export const liveUrl = (id: string) => websocketUrl(`${base}/${id}/live`)
