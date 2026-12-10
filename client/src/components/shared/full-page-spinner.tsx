import { Spinner } from "@/components/ui/spinner"
import { useT } from "@/i18n/use-t"

export function FullPageSpinner({ label }: { label?: string }) {
  const t = useT()
  return (
    <div
      className="flex min-h-svh items-center justify-center"
      role="status"
      aria-label={label ?? t.ui.loading}
    >
      <Spinner className="size-6 text-muted-foreground" />
    </div>
  )
}
