import logo from "@/assets/logo.png"

export function Navbar() {
  return (
    <header className="border-b border-white/10 bg-sidebar">
      <nav aria-label="Navigazione principale" className="mx-auto flex h-20 max-w-[1800px] items-center gap-6 px-4 sm:px-8">
        <img src={logo} alt="OCIMA" className="w-32" />
      </nav>
    </header>
  )
}
