import { useState } from "react"

import type { Axis, Components } from "@/api/types"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { armText, useComponentCatalog } from "@/features/experiments/queries"
import { useLocale, useT } from "@/i18n/use-t"

const axes: Axis[] = ["llm", "retriever", "memory"]

/**
 * Picks an explicit (llm, retriever, memory) combination. The result is a new
 * *pinned* conversation; existing conversations never change arms.
 */
export function PinConversationDialog({
  open,
  onOpenChange,
  initial,
  pending,
  onConfirm,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  initial?: Components
  pending?: boolean
  onConfirm: (components: Components) => void
}) {
  const { data: catalog } = useComponentCatalog()
  const t = useT()
  const locale = useLocale()
  const [value, setValue] = useState<Partial<Components>>(initial ?? {})
  const complete = axes.every((axis) => !!value[axis])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t.workspace.pinTitle}</DialogTitle>
          <DialogDescription>{t.workspace.pinDescription}</DialogDescription>
        </DialogHeader>
        <FieldGroup>
          {axes.map((axis) => (
            <Field key={axis}>
              <FieldLabel htmlFor={`pin-${axis}`}>
                {t.workspace.axes[axis]}
              </FieldLabel>
              <Select
                value={value[axis] ?? null}
                onValueChange={(arm) =>
                  setValue((v) => ({ ...v, [axis]: arm ?? undefined }))
                }
              >
                <SelectTrigger id={`pin-${axis}`} className="w-full">
                  <SelectValue placeholder={t.workspace.choose[axis]} />
                </SelectTrigger>
                <SelectContent>
                  {catalog?.[axis].map((arm) => (
                    <SelectItem
                      key={arm.id}
                      value={arm.id}
                      disabled={!arm.enabled}
                    >
                      <span className="font-mono text-xs">{arm.id}</span>
                      <span className="truncate text-muted-foreground">
                        {armText(arm, locale)}
                      </span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          ))}
        </FieldGroup>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t.common.cancel}
          </Button>
          <Button
            disabled={!complete || pending}
            onClick={() => {
              if (complete) onConfirm(value as Components)
            }}
          >
            {pending && <Spinner />}
            {t.workspace.create}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
