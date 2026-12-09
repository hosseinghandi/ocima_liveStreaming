import type { ReactNode } from "react"
import { Navbar } from "./Navbar"
import type { Camera, CameraView } from "@/types"

export function AppLayout({ children, cameras, view, onView }: { children: ReactNode; cameras: Camera[]; view: CameraView; onView: (view: CameraView) => void }) {
  return (
    <div className="min-h-screen">
      <Navbar cameras={cameras} view={view} onView={onView} />
      <main className="mx-auto max-w-[1800px] px-3 py-3 sm:px-4">{children}</main>
    </div>
  )
}
