import * as React from "react"
import { Slider as Primitive } from "radix-ui"
import { cn } from "@/lib/utils"

function Slider({ className, "aria-label": label, ...props }: React.ComponentProps<typeof Primitive.Root>) {
  return (
    <Primitive.Root className={cn("relative flex h-4 w-full touch-none items-center select-none data-[disabled]:opacity-40", className)} {...props}>
      <Primitive.Track className="relative h-1.5 w-full grow overflow-hidden rounded-full bg-border-strong">
        <Primitive.Range className="absolute h-full bg-primary" />
      </Primitive.Track>
      <Primitive.Thumb aria-label={label} className="block size-3.5 rounded-full border-2 border-primary bg-white shadow-sm outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2" />
    </Primitive.Root>
  )
}

export { Slider }
