import { cn } from "cn"
import { Loader2Icon } from "lucide-react"

import { useT } from "@/i18n/use-t"

// Local change: the label below comes from the dictionaries (useT); keep it on upgrades.
function Spinner({ className, ...props }: React.ComponentProps<"svg">) {
  const t = useT()
  return (
    <Loader2Icon
      data-slot="spinner"
      role="status"
      aria-label={t.ui.loading}
      className={cn("size-4 animate-spin", className)}
      {...props}
    />
  )
}

export { Spinner }
