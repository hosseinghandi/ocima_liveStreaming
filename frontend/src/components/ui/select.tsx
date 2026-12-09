import * as React from "react"
import { Select as Primitive } from "radix-ui"
import { Check, ChevronDown } from "lucide-react"
import { cn } from "@/lib/utils"

const Select = Primitive.Root
const SelectValue = Primitive.Value

function SelectTrigger({ className, children, ...props }: React.ComponentProps<typeof Primitive.Trigger>) {
  return (
    <Primitive.Trigger className={cn("flex h-9 w-full items-center justify-between gap-2 rounded-md border border-input bg-background px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50", className)} {...props}>
      {children}<Primitive.Icon><ChevronDown className="size-4" /></Primitive.Icon>
    </Primitive.Trigger>
  )
}

function SelectContent({ children, ...props }: React.ComponentProps<typeof Primitive.Content>) {
  return (
    <Primitive.Portal>
      <Primitive.Content className="z-[60] overflow-hidden rounded-md border bg-background shadow-md" position="popper" {...props}>
        <Primitive.Viewport className="p-1">{children}</Primitive.Viewport>
      </Primitive.Content>
    </Primitive.Portal>
  )
}

function SelectItem({ children, className, ...props }: React.ComponentProps<typeof Primitive.Item>) {
  return (
    <Primitive.Item className={cn("relative flex cursor-pointer select-none items-center rounded-sm py-1.5 pl-8 pr-3 text-sm outline-none focus:bg-accent data-[disabled]:opacity-50", className)} {...props}>
      <span className="absolute left-2"><Primitive.ItemIndicator><Check className="size-4" /></Primitive.ItemIndicator></span>
      <Primitive.ItemText>{children}</Primitive.ItemText>
    </Primitive.Item>
  )
}

export { Select, SelectContent, SelectItem, SelectTrigger, SelectValue }
