import type { Pdf } from "@/api/types"
import type { Locale } from "@/i18n/locales"
import { messages } from "@/i18n/messages"
import { formatBytes } from "@/lib/format"

/** "12 pages · 1.2 MB · 3 conversations" */
export function pdfMetaLine(pdf: Pdf, locale: Locale): string {
  const t = messages[locale].library
  const parts: string[] = []
  if (pdf.page_count !== null) parts.push(t.pages(pdf.page_count))
  parts.push(formatBytes(pdf.size_bytes, locale))
  if (pdf.conversation_count !== undefined) {
    parts.push(t.conversations(pdf.conversation_count))
  }
  return parts.join(" · ")
}
