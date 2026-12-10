import type { Locale } from "@/i18n/locales"
import { messages } from "@/i18n/messages"

/** The API's default title for a new conversation; a test on the API pins the format. */
const DEFAULT_TITLE = /^Conversation (\d+)$/

/**
 * A conversation's title as shown: the API's English default, "Conversation N", in the language
 * in use; any other title as the user wrote it.
 */
export function conversationTitle(title: string, locale: Locale): string {
  const match = DEFAULT_TITLE.exec(title)
  return match
    ? messages[locale].workspace.defaultTitle(Number(match[1]))
    : title
}
