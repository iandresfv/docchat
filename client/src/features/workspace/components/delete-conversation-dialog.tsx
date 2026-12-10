import type { ConversationSummary } from "@/api/types"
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
import { useLocale, useT } from "@/i18n/use-t"

import { conversationTitle } from "../title"

export function DeleteConversationDialog({
  conversation,
  pending,
  onCancel,
  onConfirm,
}: {
  conversation: ConversationSummary | null
  pending?: boolean
  onCancel: () => void
  onConfirm: (conversation: ConversationSummary) => void
}) {
  const t = useT()
  const locale = useLocale()
  return (
    <AlertDialog
      open={conversation !== null}
      onOpenChange={(open) => {
        if (!open && !pending) onCancel()
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{t.workspace.deleteTitle}</AlertDialogTitle>
          <AlertDialogDescription>
            {t.workspace.deleteDescription(
              conversationTitle(conversation?.title ?? "", locale)
            )}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending}>
            {t.common.cancel}
          </AlertDialogCancel>
          <AlertDialogAction
            variant="destructive"
            disabled={pending}
            onClick={() => {
              if (conversation) onConfirm(conversation)
            }}
          >
            {pending && <Spinner />}
            {t.common.delete}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
