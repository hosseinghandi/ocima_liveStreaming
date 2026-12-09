import * as React from "react"
import { Switch as Primitive } from "radix-ui"
import { cn } from "@/lib/utils"

function Switch({ className, ...props }: React.ComponentProps<typeof Primitive.Root>) {
  return (
    <Primitive.Root className={cn("inline-flex h-5 w-9 shrink-0 items-center rounded-full bg-border-strong transition-colors outline-none data-[state=checked]:bg-primary focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-40", className)} {...props}>
      <Primitive.Thumb className="block size-4 translate-x-0.5 rounded-full bg-white shadow-sm transition-transform data-[state=checked]:translate-x-[18px]" />
    </Primitive.Root>
  )
}

export { Switch }
