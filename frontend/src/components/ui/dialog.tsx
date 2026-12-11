import * as React from "react"
import { Dialog as Primitive } from "radix-ui"
import { X } from "lucide-react"
import { cn } from "@/lib/utils"
import { useToast } from "@/components/ui/toast"

const Dialog = Primitive.Root
const DialogTitle = Primitive.Title
const DialogDescription = Primitive.Description

function DialogContent({ className, children, ...props }: React.ComponentProps<typeof Primitive.Content>) {
  const { setDialogContainer } = useToast()
  const content = React.useCallback((node: HTMLDivElement | null) => {
    setDialogContainer(node)
  }, [setDialogContainer])
  return (
    <Primitive.Portal>
      <Primitive.Overlay className="fixed inset-0 z-50 bg-black/70" />
      <Primitive.Content {...props} ref={content} className={cn("fixed left-1/2 top-1/2 z-50 max-h-[90vh] w-[min(94vw,42rem)] -translate-x-1/2 -translate-y-1/2 overflow-auto rounded-xl border bg-background p-6 shadow-xl outline-none", className)}>
        {children}
        <Primitive.Close className="absolute right-4 top-4 rounded-md p-1 text-muted-foreground hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring" aria-label="Chiudi">
          <X className="size-4" />
        </Primitive.Close>
      </Primitive.Content>
    </Primitive.Portal>
  )
}

export { Dialog, DialogContent, DialogDescription, DialogTitle }
