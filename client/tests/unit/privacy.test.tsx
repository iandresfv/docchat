import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { describe, expect, it } from "vitest"

import { PrivacyEn } from "@/features/legal/privacy.en"
import { PrivacyEs } from "@/features/legal/privacy.es"
import { PROCESSORS } from "@/features/legal/processors"

function outline(Page: () => React.JSX.Element) {
  const { unmount } = render(
    <MemoryRouter>
      <Page />
    </MemoryRouter>
  )
  const shape = {
    sections: screen.getAllByRole("heading", { level: 2 }).length,
    items: screen.getAllByRole("listitem").length,
    paragraphs: document.querySelectorAll("p").length,
    processors: PROCESSORS.filter(
      (p) => screen.queryByRole("link", { name: p.name }) !== null
    ).length,
    code: [...document.querySelectorAll("code")].map((c) => c.textContent),
  }
  unmount()
  return shape
}

describe("the privacy page", () => {
  it("says the same in every language: same sections, items and processors", () => {
    const en = outline(PrivacyEn)
    expect(en.processors).toBe(PROCESSORS.length)
    expect(outline(PrivacyEs)).toEqual(en)
  })
})
