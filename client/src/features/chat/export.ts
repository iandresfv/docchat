import type { Message } from "@/api/types"
import type { Locale } from "@/i18n/locales"
import { messages as dictionaries } from "@/i18n/messages"

/** `# <title>` + `**You:**` / `**DocChat:**` turns, page refs kept. */
export function conversationToMarkdown(
  title: string,
  messages: Message[],
  locale: Locale
): string {
  const t = dictionaries[locale].chat.export
  const lines = [`# ${title}`, ""]
  for (const m of messages) {
    if (m.role === "system") continue
    const who = m.role === "human" ? `**${t.you}:**` : "**DocChat:**"
    lines.push(`${who} ${m.content.trim()}`, "")
    if (m.role === "assistant" && m.sources?.length) {
      const pages = [...new Set(m.sources.map((s) => s.page))].sort(
        (a, b) => a - b
      )
      const cited = pages.map((p) => `p.${p}`).join(", ")
      lines.push(`_${t.sources}: ${cited}_`, "")
    }
  }
  return lines.join("\n")
}

export function downloadText(
  filename: string,
  text: string,
  type = "text/markdown"
) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement("a")
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

/** A file name from a title; accented letters keep their base letter ("Conversación" → "conversacion"). */
export function slugify(value: string, fallback: string): string {
  return (
    value
      .normalize("NFD")
      .replace(/\p{Diacritic}/gu, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "")
      .slice(0, 60) || fallback
  )
}
