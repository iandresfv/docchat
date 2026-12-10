import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it } from "vitest"

import { authApi } from "@/api/endpoints/auth"
import { DEMO_USER } from "@/mocks/db"
import { routes } from "@/routes"

import { renderRoutes } from "../utils"

describe("app shell", () => {
  beforeEach(async () => {
    await authApi.signin(DEMO_USER)
  })

  it("redirects / to the library inside the app layout", async () => {
    const { router: memory } = renderRoutes(routes, "/")
    expect(
      await screen.findByRole("heading", { name: "Library" })
    ).toBeInTheDocument()
    expect(memory.state.location.pathname).toBe("/documents")
    expect(
      screen.getAllByRole("link", { name: "Experiments" }).length
    ).toBeGreaterThan(0)
  })

  it("offers the ways to support the project from the sidebar", async () => {
    const user = userEvent.setup()
    renderRoutes(routes, "/documents")

    await user.click(
      await screen.findByRole("button", { name: "Support DocChat" })
    )

    for (const [name, href] of [
      ["Buy me a coffee", "https://ko-fi.com/nachovalladares"],
      ["GitHub Sponsors", "https://github.com/sponsors/iandresfv"],
    ] as const) {
      const item = await screen.findByRole("menuitem", {
        name: new RegExp(name),
      })
      expect(item).toHaveAttribute("href", href)
      expect(item).toHaveAttribute("target", "_blank")
    }
  })

  it("renders the not-found page for unknown routes", async () => {
    renderRoutes(routes, "/nope")
    expect(
      await screen.findByRole("heading", { name: "Page not found" })
    ).toBeInTheDocument()
  })
})
