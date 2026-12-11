import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react"
import { createPortal } from "react-dom"
import { AlertCircle, X } from "lucide-react"
import { Toast as Primitive } from "radix-ui"

type Notice = { id: number; title: string; message: string }
type ToastContextValue = {
  showError: (title: string, message: string) => void
  setDialogContainer: (container: HTMLElement | null) => void
}

const ToastContext = createContext<ToastContextValue | null>(null)
let nextId = 0

export function ToastProvider({ children }: { children: ReactNode }) {
  const [notices, setNotices] = useState<Notice[]>([])
  const [dialogContainer, setDialogContainer] = useState<HTMLElement | null>(null)
  const showError = useCallback((title: string, message: string) => {
    const notice = { id: ++nextId, title, message }
    setNotices((current) => current.some((item) => item.title === title && item.message === message) ? current : [...current, notice])
  }, [])
  const context = useMemo(() => ({ showError, setDialogContainer }), [showError])
  const viewport = (
    <Primitive.Viewport
      className={`${dialogContainer ? "absolute bottom-14" : "fixed bottom-0"} right-0 z-[100] flex max-h-[60vh] w-full max-w-sm flex-col gap-2 overflow-y-auto p-4 outline-none`}
      label="Notifiche"
    />
  )

  return (
    <ToastContext.Provider value={context}>
      <Primitive.Provider duration={Infinity} label="Notifica">
        {children}
        {notices.map((notice) => (
          <Primitive.Root
            key={notice.id}
            className="relative flex items-start gap-3 rounded-xl border border-destructive/30 bg-white p-4 pr-11 text-foreground shadow-xl"
            onOpenChange={(open) => { if (!open) setNotices((current) => current.filter((item) => item.id !== notice.id)) }}
            onEscapeKeyDown={(event) => event.preventDefault()}
            onSwipeStart={(event) => event.preventDefault()}
            onSwipeEnd={(event) => event.preventDefault()}
          >
            <AlertCircle className="mt-0.5 size-5 shrink-0 text-destructive" aria-hidden="true" />
            <div className="min-w-0">
              <Primitive.Title className="text-sm font-semibold">{notice.title}</Primitive.Title>
              <Primitive.Description className="mt-1 break-words text-sm text-ink-secondary">{notice.message}</Primitive.Description>
            </div>
            <Primitive.Close aria-label="Chiudi notifica" className="absolute right-3 top-3 rounded-md p-1 text-ink-secondary hover:bg-muted focus-visible:outline-2 focus-visible:outline-primary">
              <X className="size-4" />
            </Primitive.Close>
          </Primitive.Root>
        ))}
        {dialogContainer ? createPortal(viewport, dialogContainer) : viewport}
      </Primitive.Provider>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const context = useContext(ToastContext)
  if (!context) throw new Error("ToastProvider mancante.")
  return context
}
