import { http } from "@/lib/http"
import type { Camera } from "./types"

const base = "/api/cameras"

export const listCameras = () => http<Camera[]>(base)
export const startCamera = (id: string) => http(`${base}/${id}/start`, "POST")
export const frameUrl = (id: string) => `${base}/${id}/frame`
