import { ArrowDown } from "lucide-react"
import { Fragment, type ReactNode, useEffect } from "react"
import { StickToBottom, useStickToBottomContext } from "use-stick-to-bottom"

import type { Message } from "@/api/types"
import { Button } from "@/components/ui/button"
import { INTL_TAG, type Locale } from "@/i18n/locales"
import { messages as dictionaries } from "@/i18n/messages"
import { useLocale, useT } from "@/i18n/use-t"

import { AssistantMessage } from "./assistant-message"
import { UserMessage } from "./user-message"

function dayLabel(iso: string, locale: Locale): string {
  const t = dictionaries[locale].chat
  const date = new Date(iso)
  const today = new Date()
  const yesterday = new Date()
  yesterday.setDate(today.getDate() - 1)
  if (date.toDateString() === today.toDateString()) return t.today
  if (date.toDateString() === yesterday.toDateString()) return t.yesterday
  return date.toLocaleDateString(INTL_TAG[locale], {
    month: "short",
    day: "numeric",
    year: date.getFullYear() === today.getFullYear() ? undefined : "numeric",
  })
}

interface Props {
  messages: Message[]
  /** Rendered after the last message (pending/streaming answer, error). */
  tail?: ReactNode
  busy?: boolean
  renderActions?: (message: Message) => ReactNode
}

/**
 * `role="log"` message list that sticks to the bottom while new content
 * arrives, with a "Jump to latest" pill when scrolled away.
 */
export function MessageList({ messages, tail, busy, renderActions }: Props) {
  const locale = useLocale()
  const t = useT().chat
  return (
    <StickToBottom
      className="relative min-h-0 flex-1"
      resize="smooth"
      initial="instant"
    >
      <StickToBottom.Content
        role="log"
        aria-label={t.messages}
        aria-busy={busy}
        className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-6 md:px-6"
      >
        {messages.map((message, index) => {
          const label = dayLabel(message.created_at, locale)
          const previous = messages[index - 1]
          const showDay =
            !previous || dayLabel(previous.created_at, locale) !== label
          return (
            <Fragment key={message.id}>
              {showDay && (
                <div className="flex items-center gap-3 text-xs text-muted-foreground">
                  <span className="h-px flex-1 bg-border" />
                  {label}
                  <span className="h-px flex-1 bg-border" />
                </div>
              )}
              {message.role === "human" ? (
                <UserMessage message={message} />
              ) : message.role === "assistant" ? (
                <AssistantMessage
                  message={message}
                  actions={renderActions?.(message)}
                />
              ) : null}
            </Fragment>
          )
        })}
        {tail}
      </StickToBottom.Content>
      <FollowNewTurns lastMessage={messages.at(-1)} />
      <JumpToLatest />
    </StickToBottom>
  )
}

/**
 * Sending a message always returns to the bottom, even if the reader had
 * scrolled up (e.g. after opening a citation), so the answer stays in view.
 */
function FollowNewTurns({ lastMessage }: { lastMessage: Message | undefined }) {
  const { scrollToBottom } = useStickToBottomContext()
  const lastHumanId = lastMessage?.role === "human" ? lastMessage.id : null
  useEffect(() => {
    if (lastHumanId) void scrollToBottom()
  }, [lastHumanId, scrollToBottom])
  return null
}

function JumpToLatest() {
  const { isAtBottom, scrollToBottom } = useStickToBottomContext()
  const t = useT().chat
  if (isAtBottom) return null
  return (
    <Button
      variant="outline"
      size="sm"
      className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full bg-background shadow-sm"
      onClick={() => void scrollToBottom()}
    >
      <ArrowDown data-icon="inline-start" />
      {t.jumpToLatest}
    </Button>
  )
}
