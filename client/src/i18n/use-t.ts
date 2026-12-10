import { useEffect } from "react"

import { usePreferences } from "@/stores/preferences"

import { type Locale, resolveLocale } from "./locales"
import { type Messages, messages } from "./messages"

/** Key also read by `public/boot.js`, which sets `<html lang>` before first paint. */
export const LANGUAGE_STORAGE_KEY = "docchat.lang"

/** The locale in use, read once: for code that runs outside a render, such as a toast. */
export function currentLocale(): Locale {
  return resolveLocale(usePreferences.getState().language, navigator.languages)
}

/** The locale in use. Re-renders the caller when the preference changes. */
export function useLocale(): Locale {
  const language = usePreferences((s) => s.language)
  return resolveLocale(language, navigator.languages)
}

/**
 * The dictionary of the locale in use. Components read their text from it while rendering;
 * functions outside React take it (or the locale) as a parameter instead, so a memoized
 * render never keeps the words of a previous language.
 */
export function useT(): Messages {
  return messages[useLocale()]
}

/** Keeps `<html lang>` and the key `boot.js` reads in step with the preference. */
export function useLanguageSync() {
  const language = usePreferences((s) => s.language)
  const locale = useLocale()

  useEffect(() => {
    document.documentElement.lang = locale
    try {
      localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
    } catch {
      // storage unavailable (private mode): the attribute is still set
    }
  }, [language, locale])
}
