export type CameraState = "stopped" | "starting" | "running" | "error"

export interface Camera {
  id: string
  name: string
  serial_number: string
  model: string
  present: boolean
  state: CameraState
  error: string | null
  warning?: string | null
  automatic?: { ExposureTime?: number; Gain?: number; BalanceRatio?: number; BalanceRatioSelector?: string; AcquisitionFrameRate?: number; AcquisitionFrameRateMax?: number }
  metrics: { width: number; height: number; fps: number; mbps: number | null; frames_received: number | null; frames_lost: number | null } | null
}

export type CameraView = "grid" | "list"

export type CameraFeature =
  | { available: false }
  | { available: true; writable: boolean; type: "enum"; value: string; options: string[] }
  | { available: true; writable: boolean; type: "integer" | "float"; value: number; min: number; max: number; step: number | null; application_min?: number; application_max?: number }
  | { available: true; writable: boolean; type: "boolean"; value: boolean }

export type CameraSettings = Record<string, CameraFeature>
export type CameraChanges = Record<string, string | number | boolean>
