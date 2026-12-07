import type { ReactNode } from "react"
import { Navbar } from "./Navbar"

export function AppLayout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <Navbar />
      <main className="mx-auto max-w-[1800px] px-4 py-6 sm:px-8">{children}</main>
    </div>
  )
}
