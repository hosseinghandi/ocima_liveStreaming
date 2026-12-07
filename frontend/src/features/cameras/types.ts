export type CameraState = "stopped" | "starting" | "running" | "error"

export interface Camera {
  id: string
  name: string
  serial_number: string
  model: string
  present: boolean
  state: CameraState
  error: string | null
}
