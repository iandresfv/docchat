import { CircleAlert, RotateCcw } from "lucide-react"

import { type ApiError, describeError } from "@/api/errors"
import {
  Alert,
  AlertAction,
  AlertDescription,
  AlertTitle,
} from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { useLocale, useT } from "@/i18n/use-t"

export function MessageError({
  error,
  secondsLeft,
  onRetry,
}: {
  error: ApiError
  secondsLeft: number
  onRetry: () => void
}) {
  const throttled =
    error.slug === "rate-limited" || error.slug === "budget-exceeded"
  const text = describeError(error, useLocale())
  const t = useT()
  return (
    <Alert variant="destructive">
      <CircleAlert />
      <AlertTitle>{text.title}</AlertTitle>
      <AlertDescription>
        {text.detail}
        {throttled && secondsLeft > 0 && (
          <span className="block">{t.chat.tryAgainIn(secondsLeft)}</span>
        )}
        {text.requestId && (
          <span className="mt-1 block font-mono text-xs">
            {t.shell.requestId}: {text.requestId}
          </span>
        )}
      </AlertDescription>
      <AlertAction>
        <Button
          size="sm"
          variant="outline"
          disabled={throttled && secondsLeft > 0}
          onClick={onRetry}
        >
          <RotateCcw data-icon="inline-start" />
          {t.common.retry}
        </Button>
      </AlertAction>
    </Alert>
  )
}
