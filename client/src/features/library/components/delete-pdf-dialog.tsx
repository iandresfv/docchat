import type { Pdf } from "@/api/types"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Spinner } from "@/components/ui/spinner"
import { useT } from "@/i18n/use-t"

import { useDeletePdf } from "../queries"

export function DeletePdfDialog({
  pdf,
  onClose,
}: {
  pdf: Pdf | null
  onClose: () => void
}) {
  const remove = useDeletePdf()
  const t = useT()

  return (
    <AlertDialog
      open={pdf !== null}
      onOpenChange={(open) => {
        if (!open && !remove.isPending) onClose()
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{t.library.deleteTitle}</AlertDialogTitle>
          <AlertDialogDescription>
            {t.library.deleteDescription(
              pdf?.name ?? "",
              pdf?.conversation_count
            )}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={remove.isPending}>
            {t.common.cancel}
          </AlertDialogCancel>
          <AlertDialogAction
            variant="destructive"
            disabled={remove.isPending}
            onClick={() => {
              if (!pdf) return
              remove.mutate(pdf, { onSuccess: onClose })
            }}
          >
            {remove.isPending && <Spinner />}
            {t.library.delete}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
