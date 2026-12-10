import { History, PanelRightOpen } from "lucide-react"

import { Button } from "@/components/ui/button"
import { useT } from "@/i18n/use-t"

/** Buttons the layout exposes in the chat header at narrower breakpoints. */
export interface WorkspaceControls {
  showHistory?: () => void
  showDocument?: () => void
}

export function HistoryButton({ onClick }: { onClick?: () => void }) {
  const t = useT()
  if (!onClick) return null
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={t.workspace.showConversations}
      onClick={onClick}
    >
      <History />
    </Button>
  )
}

export function DocumentButton({ onClick }: { onClick?: () => void }) {
  const t = useT()
  if (!onClick) return null
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={t.workspace.showDocument}
      onClick={onClick}
    >
      <PanelRightOpen />
    </Button>
  )
}
