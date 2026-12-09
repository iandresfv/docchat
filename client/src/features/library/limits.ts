import { type ApiError, describeError } from "@/api/errors"

/** Mirrors the API's MAX_UPLOAD_BYTES / MAX_PDF_PAGES; the server re-checks. */
export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024
export const MAX_PDF_PAGES = 200

const uploadErrors: Record<number, string> = {
  413: "File is larger than 20 MB",
  415: "Only PDF files are accepted",
  429: "Upload limit reached, try again later",
}

/**
 * Why an upload was refused. The API's own words when it gave them (the page limit, a quota,
 * an unreadable file); a fixed sentence when a proxy answered without them; the general
 * wording for a failure on the server.
 */
export function uploadErrorMessage(error: ApiError): string {
  if (error.status < 500 && error.detail) return error.detail
  const fixed = uploadErrors[error.status]
  if (fixed) return fixed
  const text = describeError(error)
  return text.detail ?? text.title
}

export function validatePdfFile(file: File): string | null {
  const isPdf =
    file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")
  if (!isPdf) return uploadErrors[415] ?? null
  if (file.size > MAX_UPLOAD_BYTES) return uploadErrors[413] ?? null
  return null
}
