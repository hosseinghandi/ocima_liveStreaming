import type { ReactNode } from "react"
import { Navbar } from "./Navbar"
import { useCameras } from "@/hooks/useCameras"

export function AppLayout({ children, state }: { children: ReactNode; state: ReturnType<typeof useCameras> }) {
  return (
    <div className="min-h-screen">
      <Navbar state={state} />
      <main className="mx-auto max-w-[1800px] px-3 py-3 sm:px-4">{children}</main>
    </div>
  )
}
