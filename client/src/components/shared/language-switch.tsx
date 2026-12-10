import { Fragment } from "react"

import { LANGUAGE_NAMES, LOCALES } from "@/i18n/locales"
import { useLocale, useT } from "@/i18n/use-t"
import { cn } from "@/lib/utils"
import { usePreferences } from "@/stores/preferences"

/**
 * "English · Español" for pages read before signing in. Each name is in its own language, with
 * `lang`, so a screen reader pronounces it right; the one in use is pressed.
 */
export function LanguageSwitch({ className }: { className?: string }) {
  const t = useT()
  const locale = useLocale()
  const setLanguage = usePreferences((s) => s.setLanguage)
  return (
    <div
      role="group"
      aria-label={t.settings.language}
      className={cn(
        "flex items-center justify-center gap-1.5 text-xs text-muted-foreground",
        className
      )}
    >
      {LOCALES.map((option, index) => (
        <Fragment key={option}>
          {index > 0 && <span aria-hidden>·</span>}
          <button
            type="button"
            lang={option}
            aria-pressed={option === locale}
            onClick={() => setLanguage(option)}
            className={cn(
              "rounded-sm underline-offset-4 hover:underline",
              option === locale && "font-medium text-foreground"
            )}
          >
            {LANGUAGE_NAMES[option]}
          </button>
        </Fragment>
      ))}
    </div>
  )
}
