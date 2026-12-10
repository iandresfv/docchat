import { INTL_TAG, type Locale } from "./locales"

export interface PluralForms {
  one: string
  other: string
  /** Spanish has it for round millions ("1.000.000 de páginas"); falls back to `other`. */
  many?: string
}

const rules = new Map<Locale, Intl.PluralRules>()

/** The form of a word for `n`, by the locale's plural rules. */
export function plural(locale: Locale, n: number, forms: PluralForms): string {
  let rule = rules.get(locale)
  if (!rule) {
    rule = new Intl.PluralRules(INTL_TAG[locale])
    rules.set(locale, rule)
  }
  const category = rule.select(n)
  if (category === "one") return forms.one
  if (category === "many") return forms.many ?? forms.other
  return forms.other
}
