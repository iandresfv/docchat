import { screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { authApi } from "@/api/endpoints/auth"
import { DEMO_USER } from "@/mocks/db"
import { routes } from "@/routes"

import { renderRoutes } from "../utils"

describe("privacy", () => {
  it("is reachable from the sign-in page without an account", async () => {
    const user = userEvent.setup()
    const { router } = renderRoutes(routes, "/signin")

    // The page footer's link; the sign-in card's explanation has another.
    const footer = (await screen.findAllByRole("link", { name: "Privacy" })).at(
      -1
    )
    await user.click(footer!)

    expect(
      await screen.findByRole("heading", { level: 1, name: "Privacy" })
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe("/privacy")
    for (const name of ["Anthropic", "Voyage AI", "Google", "GitHub"]) {
      expect(screen.getByRole("link", { name })).toHaveAttribute(
        "target",
        "_blank"
      )
    }
  })

  it("stays readable when signed in", async () => {
    await authApi.signin(DEMO_USER)
    renderRoutes(routes, "/privacy")

    expect(
      await screen.findByRole("heading", { name: "Deleting your data" })
    ).toBeInTheDocument()
  })
})
