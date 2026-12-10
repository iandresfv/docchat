import { describe, expect, it } from "vitest"

import {
  formatBytes,
  formatCost,
  formatDateTime,
  formatDuration,
  formatRelative,
  formatRelativeShort,
  formatTokens,
  pluralize,
} from "@/lib/format"

const now = Date.parse("2026-10-11T12:00:00Z")

describe("format", () => {
  it("formats bytes", () => {
    expect(formatBytes(512, "en")).toBe("512 B")
    expect(formatBytes(1_258_291, "en")).toBe("1.2 MB")
    expect(formatBytes(1_572_864, "es")).toBe("1,5 MB")
  })

  it("formats tokens, cost and duration like the answer meta line", () => {
    expect(formatTokens(3_900, "en")).toBe("3.9k")
    expect(formatTokens(412, "en")).toBe("412")
    expect(formatCost(0.0006, "en")).toBe("$0.0006")
    expect(formatCost(1.234, "en")).toBe("$1.23")
    expect(formatDuration(1_800, "en")).toBe("1.8 s")
  })

  it("writes Spanish numbers with a decimal comma", () => {
    expect(formatTokens(3_900, "es")).toBe("3,9k")
    expect(formatTokens(1_200_000, "es")).toBe("1,2M")
    expect(formatCost(0.0006, "es")).toBe("$0,0006")
    expect(formatDuration(1_800, "es")).toBe("1,8 s")
    expect(formatDuration(412, "es")).toBe("412 ms")
  })

  it("formats short relative times", () => {
    expect(formatRelativeShort("2026-10-11T10:00:00Z", "en", now)).toBe(
      "2 h ago"
    )
    expect(formatRelativeShort("2026-10-11T11:59:30Z", "en", now)).toBe(
      "just now"
    )
    expect(formatRelativeShort("2026-10-11T10:00:00Z", "es", now)).toBe(
      "hace 2 h"
    )
    expect(formatRelativeShort("2026-10-08T12:00:00Z", "es", now)).toBe(
      "hace 3 d"
    )
    expect(formatRelativeShort("2026-10-11T11:59:30Z", "es", now)).toBe(
      "hace un momento"
    )
  })

  it("formats relative times with the locale's words", () => {
    expect(formatRelative("2026-10-10T12:00:00Z", "en", now)).toBe("yesterday")
    expect(formatRelative("2026-10-11T09:00:00Z", "en", now)).toBe(
      "3 hours ago"
    )
    expect(formatRelative("2026-10-10T12:00:00Z", "es", now)).toBe("ayer")
    expect(formatRelative("2026-10-11T09:00:00Z", "es", now)).toBe(
      "hace 3 horas"
    )
  })

  it("names the month in a Spanish date, not only digits", () => {
    expect(formatDateTime("2026-12-09T15:00:00Z", "es")).toMatch(
      /^9 dic 2026, /
    )
    expect(formatDateTime("2026-12-09T15:00:00Z", "en")).toMatch(
      /^Dec 9, 2026, /
    )
  })

  it("pluralizes", () => {
    expect(pluralize(1, "page")).toBe("1 page")
    expect(pluralize(3, "conversation")).toBe("3 conversations")
  })
})
