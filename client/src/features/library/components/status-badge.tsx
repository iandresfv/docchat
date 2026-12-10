import type { PdfStatus } from "@/api/types"
import { Badge } from "@/components/ui/badge"
import { Spinner } from "@/components/ui/spinner"
import { useT } from "@/i18n/use-t"

const variants = {
  pending: "muted",
  processing: "warning",
  ready: "success",
  failed: "destructive",
} as const

/** Ingestion status; always text, never colour alone. */
export function StatusBadge({ status }: { status: PdfStatus }) {
  const t = useT().library
  return (
    <Badge variant={variants[status]} className="capitalize">
      {status === "processing" && <Spinner data-icon="inline-start" />}
      {t.status[status]}
    </Badge>
  )
}
