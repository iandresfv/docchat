import { describe, expect, it } from "vitest"

import { messages } from "@/i18n/messages"

/** Entries that read the same in Spanish: names and technical terms. */
const SAME_IN_SPANISH = new Set([
  "app.name",
  "support.sponsors",
  "settings.chat",
  "settings.tokens",
  "workspace.chat",
  "workspace.axes.llm",
])

/** Every string entry of a dictionary, by its dotted path. */
function strings(value: unknown, path = ""): [string, string][] {
  if (typeof value === "string") return [[path, value]]
  if (Array.isArray(value)) {
    return value.flatMap((item, i) => strings(item, `${path}.${i}`))
  }
  if (value && typeof value === "object") {
    return Object.entries(value).flatMap(([key, item]) =>
      strings(item, path ? `${path}.${key}` : key)
    )
  }
  return []
}

describe("the Spanish dictionary", () => {
  it("translates every entry that has words", () => {
    const english = new Map(strings(messages.en))
    const untranslated = strings(messages.es)
      .filter(([path, text]) => english.get(path) === text)
      .map(([path]) => path)
      .filter((path) => !SAME_IN_SPANISH.has(path))
    expect(untranslated).toEqual([])
  })
})
