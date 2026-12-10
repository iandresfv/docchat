import type { ErrorParams } from "@/api/types"

import { INTL_TAG, type Locale } from "./locales"

/** A number from a problem's `params`; 0 if the API left it out. */
export function param(params: ErrorParams, name: string): number {
  return Number(params[name] ?? 0)
}

/** A count with the locale's grouping: "1,000" or "1.000". */
export function count(locale: Locale, n: number): string {
  return n.toLocaleString(INTL_TAG[locale])
}

/** A wait in seconds, in minutes past two of them: "45 s", "12 min". */
export function wait(seconds: number): string {
  return seconds < 120 ? `${seconds} s` : `${Math.ceil(seconds / 60)} min`
}

/** Whole megabytes, as the API words storage: "200 MB". */
export function megabytes(bytes: number): string {
  return `${Math.round(bytes / 1024 / 1024)} MB`
}
