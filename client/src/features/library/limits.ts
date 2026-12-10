import { type ApiError, describeError } from "@/api/errors"
import type { Locale } from "@/i18n/locales"
import { messages } from "@/i18n/messages"

/** Mirrors the API's MAX_UPLOAD_BYTES / MAX_PDF_PAGES; the server re-checks. */
export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024
export const MAX_PDF_PAGES = 200

function fixedReason(status: number, locale: Locale): string | undefined {
  const t = messages[locale].upload
  if (status === 413) return t.tooLarge
  if (status === 415) return t.notPdf
  if (status === 429) return t.limited
  return undefined
}

/**
 * Why an upload was refused. The API's reason when it gave one (the page limit, a quota, an
 * unreadable file); a fixed sentence when a proxy answered without one; the general wording
 * for a failure on the server.
 */
export function uploadErrorMessage(error: ApiError, locale: Locale): string {
  const text = describeError(error, locale)
  if (error.status < 500 && text.detail) return text.detail
  return fixedReason(error.status, locale) ?? text.detail ?? text.title
}

export function validatePdfFile(file: File, locale: Locale): string | null {
  const isPdf =
    file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")
  if (!isPdf) return fixedReason(415, locale) ?? null
  if (file.size > MAX_UPLOAD_BYTES) return fixedReason(413, locale) ?? null
  return null
}
