export const LOCALES = ["en", "es"] as const

export type Locale = (typeof LOCALES)[number]

/** "system" follows the browser's languages until the user picks one. */
export type LanguagePreference = "system" | Locale

/**
 * The locales the app offers. Spanish joins once every screen reads its text from the
 * dictionaries; until then every preference resolves to English. `public/boot.js` keeps the
 * same list.
 */
export const OFFERED: readonly Locale[] = ["en"]

/** The tag `Intl` formats with: Spanish follows Chile's conventions (`9 dic`, `1,5 MB`). */
export const INTL_TAG: Record<Locale, string> = { en: "en", es: "es-CL" }

/**
 * The locale to show: the one chosen, or, for "system", the first of the browser's languages
 * whose primary subtag is offered (`["pt-BR", "es", "en"]` → `es`). English otherwise.
 */
export function resolveLocale(
  preference: LanguagePreference,
  languages: readonly string[],
  offered: readonly Locale[] = OFFERED
): Locale {
  if (preference !== "system") {
    return offered.includes(preference) ? preference : "en"
  }
  for (const language of languages) {
    const primary = language.split("-")[0]?.toLowerCase()
    const match = offered.find((locale) => locale === primary)
    if (match) return match
  }
  return "en"
}
