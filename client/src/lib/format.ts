import { INTL_TAG, type Locale } from "@/i18n/locales"
import { messages } from "@/i18n/messages"

const KB = 1024
const MB = KB * 1024

const DECIMAL_SEPARATOR: Record<Locale, string> = { en: ".", es: "," }

/** `value` with `digits` decimals and the locale's separator: "1.5" or "1,5". */
function decimal(value: number, digits: number, locale: Locale): string {
  return value.toFixed(digits).replace(".", DECIMAL_SEPARATOR[locale])
}

export function formatBytes(bytes: number, locale: Locale): string {
  if (bytes >= MB) return `${decimal(bytes / MB, 1, locale)} MB`
  if (bytes >= KB) return `${Math.round(bytes / KB)} KB`
  return `${bytes} B`
}

const relativeFormats = new Map<Locale, Intl.RelativeTimeFormat>()
const units: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 31_536_000],
  ["month", 2_592_000],
  ["week", 604_800],
  ["day", 86_400],
  ["hour", 3_600],
  ["minute", 60],
]

/** "2 days ago", "yesterday", "just now". */
export function formatRelative(
  iso: string,
  locale: Locale,
  now = Date.now()
): string {
  let rtf = relativeFormats.get(locale)
  if (!rtf) {
    rtf = new Intl.RelativeTimeFormat(INTL_TAG[locale], { numeric: "auto" })
    relativeFormats.set(locale, rtf)
  }
  const seconds = Math.round((new Date(iso).getTime() - now) / 1000)
  for (const [unit, size] of units) {
    if (Math.abs(seconds) >= size)
      return rtf.format(Math.round(seconds / size), unit)
  }
  return messages[locale].time.justNow
}

/** Compact relative time for dense rows: "2 h ago", "3 d ago". */
export function formatRelativeShort(
  iso: string,
  locale: Locale,
  now = Date.now()
): string {
  const time = messages[locale].time
  const seconds = Math.max(
    0,
    Math.round((now - new Date(iso).getTime()) / 1000)
  )
  if (seconds < 60) return time.justNow
  if (seconds < 3_600) return time.minutesAgo(Math.floor(seconds / 60))
  if (seconds < 86_400) return time.hoursAgo(Math.floor(seconds / 3_600))
  if (seconds < 604_800) return time.daysAgo(Math.floor(seconds / 86_400))
  return new Date(iso).toLocaleDateString(INTL_TAG[locale], {
    month: "short",
    day: "numeric",
  })
}

/** "Dec 9, 2026, 12:04 PM"; "9 dic 2026, 12:04 p. m." (es-CL's medium date is all digits). */
const DATE_TIME: Record<Locale, Intl.DateTimeFormatOptions> = {
  en: { dateStyle: "medium", timeStyle: "short" },
  es: {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  },
}

export function formatDateTime(iso: string, locale: Locale): string {
  return new Date(iso).toLocaleString(INTL_TAG[locale], DATE_TIME[locale])
}

export function formatTime(iso: string, locale: Locale): string {
  return new Date(iso).toLocaleTimeString(INTL_TAG[locale], {
    hour: "numeric",
    minute: "2-digit",
  })
}

/** "3.9k", "412", "1.2M". */
export function formatTokens(n: number, locale: Locale): string {
  if (n >= 1_000_000) return `${decimal(n / 1_000_000, 1, locale)}M`
  if (n >= 1_000) return `${decimal(n / 1_000, 1, locale)}k`
  return String(n)
}

/** Small LLM costs need more precision: "$0.0006", "$1.24". */
export function formatCost(usd: number, locale: Locale): string {
  if (usd === 0) return "$0"
  if (usd < 0.01) return `$${decimal(usd, 4, locale)}`
  return `$${decimal(usd, 2, locale)}`
}

/** A similarity score, two decimals: "0.87" or "0,87". */
export function formatScore(score: number, locale: Locale): string {
  return decimal(score, 2, locale)
}

export function formatDuration(ms: number, locale: Locale): string {
  return ms < 1000 ? `${ms} ms` : `${decimal(ms / 1000, 1, locale)} s`
}
