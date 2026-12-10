import { describe, expect, it } from "vitest"

import { armText, formatMean } from "@/features/experiments/queries"
import { conversationTitle } from "@/features/workspace/title"
import { LOCALES, resolveLocale } from "@/i18n/locales"
import { messages } from "@/i18n/messages"
import { plural } from "@/i18n/plural"
import { usePreferences } from "@/stores/preferences"

describe("resolveLocale", () => {
  it("follows the first offered language of the browser", () => {
    expect(resolveLocale("system", ["pt-BR", "es", "en"], LOCALES)).toBe("es")
    expect(resolveLocale("system", ["es-CL"], LOCALES)).toBe("es")
    expect(resolveLocale("system", ["EN-us", "es"], LOCALES)).toBe("en")
  })

  it("falls back to English", () => {
    expect(resolveLocale("system", ["fr", "de"], LOCALES)).toBe("en")
    expect(resolveLocale("system", [], LOCALES)).toBe("en")
  })

  it("keeps a chosen language over the browser's", () => {
    expect(resolveLocale("es", ["en-US"], LOCALES)).toBe("es")
    expect(resolveLocale("en", ["es"], LOCALES)).toBe("en")
  })

  it("resolves only to the languages offered", () => {
    expect(resolveLocale("es", ["es"], ["en"])).toBe("en")
    expect(resolveLocale("system", ["es"], ["en"])).toBe("en")
  })
})

describe("plural", () => {
  const pages = (n: number) => ({ one: "1 página", other: `${n} páginas` })

  it("picks the locale's form", () => {
    expect(plural("es", 1, pages(1))).toBe("1 página")
    expect(plural("es", 0, pages(0))).toBe("0 páginas")
    expect(plural("en", 2, { one: "1 page", other: "2 pages" })).toBe("2 pages")
  })

  it("falls back to `other` when Spanish asks for `many`", () => {
    expect(plural("es", 1_000_000, pages(1_000_000))).toBe("1000000 páginas")
    expect(plural("es", 1_000_000, { ...pages(1), many: "many" })).toBe("many")
  })
})

describe("the language preference", () => {
  it("starts as system and is filled in for preferences saved before it", async () => {
    expect(usePreferences.getState().language).toBe("system")
    localStorage.setItem(
      "docchat.preferences",
      JSON.stringify({ state: { theme: "dark" }, version: 1 })
    )
    await usePreferences.persist.rehydrate()
    expect(usePreferences.getState()).toMatchObject({
      theme: "dark",
      language: "system",
    })
  })
})

describe("conversationTitle", () => {
  it("shows the API's default title in the language in use", () => {
    expect(conversationTitle("Conversation 3", "es")).toBe("Conversación 3")
    expect(conversationTitle("Conversation 3", "en")).toBe("Conversation 3")
  })

  it("keeps any other title as written", () => {
    expect(conversationTitle("Conversation 3 notes", "es")).toBe(
      "Conversation 3 notes"
    )
    expect(conversationTitle("Budget review", "es")).toBe("Budget review")
  })
})

describe("plural forms in the dictionaries", () => {
  it("picks the singular for one", () => {
    expect(messages.es.library.pages(1)).toBe("1 página")
    expect(messages.es.workspace.messages(0)).toBe("0 mensajes")
    expect(messages.en.library.conversations(1)).toBe("1 conversation")
  })
})

describe("experiments in another language", () => {
  const arm = { id: "mmr_k4", description: "MMR, k = 4", enabled: true }

  it("describes an arm from the dictionary, or the API's English for a new one", () => {
    expect(armText(arm, "es")).toBe("MMR, k = 4, fetch_k = 16, λ = 0,5")
    expect(armText(arm, "en")).toBe("MMR, k = 4")
    expect(armText({ ...arm, id: "new_arm" }, "es")).toBe("MMR, k = 4")
  })

  it("prints a mean with the locale's decimal separator", () => {
    expect(formatMean(0.5, "es")).toBe("+0,50")
    expect(formatMean(-0.25, "en")).toBe("-0.25")
    expect(formatMean(null, "es")).toBe("—")
  })
})
