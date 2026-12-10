import { MoreHorizontal, RefreshCw, Trash2 } from "lucide-react"

import type { Pdf } from "@/api/types"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { useT } from "@/i18n/use-t"

export function PdfActionsMenu({
  pdf,
  onDelete,
  onRetry,
}: {
  pdf: Pdf
  onDelete: (pdf: Pdf) => void
  onRetry: (pdf: Pdf) => void
}) {
  const t = useT().library
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={t.actionsFor(pdf.name)}
          />
        }
      >
        <MoreHorizontal />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-44">
        {pdf.status === "failed" && (
          <>
            <DropdownMenuItem onClick={() => onRetry(pdf)}>
              <RefreshCw />
              {t.retryIngestion}
            </DropdownMenuItem>
            <DropdownMenuSeparator />
          </>
        )}
        <DropdownMenuItem variant="destructive" onClick={() => onDelete(pdf)}>
          <Trash2 />
          {t.delete}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
