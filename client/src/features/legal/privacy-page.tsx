import type { Locale } from "@/i18n/locales"
import { useLocale } from "@/i18n/use-t"

import { PrivacyEn } from "./privacy.en"
import { PrivacyEs } from "./privacy.es"

/**
 * The privacy page is legal text, written whole in each language rather than assembled from
 * dictionary entries. English is the reference; the route loads this module lazily, so the
 * other languages never weigh on the main bundle.
 */
const pages: Record<Locale, () => React.JSX.Element> = {
  en: PrivacyEn,
  es: PrivacyEs,
}

export function PrivacyPage() {
  const Page = pages[useLocale()]
  return <Page />
}
