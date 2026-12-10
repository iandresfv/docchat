import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http as mock, HttpResponse } from "msw"
import { describe, expect, it } from "vitest"

import { authApi } from "@/api/endpoints/auth"
import { http } from "@/api/http"
import type { SignInMethods, User } from "@/api/types"
import { DEMO_USER, refreshCookie } from "@/mocks/db"
import { routes } from "@/routes"
import { useSession } from "@/stores/session"

import { server } from "../msw/server"
import { renderRoutes } from "../utils"

function offer(methods: SignInMethods) {
  server.use(
    mock.get("*/api/v1/auth/providers", () => HttpResponse.json(methods))
  )
}

async function signInDemo() {
  const res = await authApi.signin(DEMO_USER)
  return res
}

describe("auth", () => {
  it("redirects anonymous users to sign in with returnTo", async () => {
    const { router } = renderRoutes(routes, "/documents")
    expect(
      await screen.findByRole("heading", { name: "Sign in" })
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe("/signin")
    expect(router.state.location.search).toBe("?returnTo=%2Fdocuments")
  })

  it("signs in and lands on returnTo", async () => {
    const user = userEvent.setup()
    const { router } = renderRoutes(routes, "/signin?returnTo=%2Fexperiments")
    await user.type(await screen.findByLabelText("Email"), DEMO_USER.email)
    await user.type(screen.getByLabelText("Password"), DEMO_USER.password)
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/experiments")
    })
    expect(useSession.getState().user?.email).toBe(DEMO_USER.email)
  })

  it("shows a generic error on bad credentials and clears the password", async () => {
    const user = userEvent.setup()
    renderRoutes(routes, "/signin")
    await user.type(await screen.findByLabelText("Email"), DEMO_USER.email)
    await user.type(screen.getByLabelText("Password"), "wrong-password")
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(
      await screen.findByText("Invalid email or password.")
    ).toBeInTheDocument()
    expect(screen.getByLabelText("Password")).toHaveValue("")
    expect(screen.getByLabelText("Password")).toHaveFocus()
  })

  it("validates the signup form on blur", async () => {
    const user = userEvent.setup()
    renderRoutes(routes, "/signup")
    await user.type(await screen.findByLabelText("Email"), "not-an-email")
    await user.type(screen.getByLabelText("Password"), "short")
    await user.click(screen.getByLabelText("Confirm password"))
    expect(
      await screen.findByText("Enter a valid email address.")
    ).toBeInTheDocument()
    expect(
      await screen.findByText("Use at least 10 characters.")
    ).toBeInTheDocument()
  })

  it("leaves empty fields alone until the form is submitted", async () => {
    offer({ password: true, oauth: ["google", "github"] })
    const user = userEvent.setup()
    renderRoutes(routes, "/signin")
    await waitFor(() => expect(screen.getByLabelText("Email")).toHaveFocus())
    await user.tab()
    await user.tab()
    expect(screen.queryByText("Enter a valid email address.")).toBeNull()
    expect(screen.queryByText("Enter your password.")).toBeNull()

    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(
      await screen.findByText("Enter a valid email address.")
    ).toBeInTheDocument()
    expect(screen.getByText("Enter your password.")).toBeInTheDocument()
  })

  it("restores the session from the refresh cookie on reload", async () => {
    await signInDemo()
    expect(refreshCookie.get()).not.toBeNull()
    const { router } = renderRoutes(routes, "/documents")
    expect(
      await screen.findByRole("heading", { name: "Library" })
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe("/documents")
  })

  it("refreshes an expired access token transparently, once", async () => {
    const res = await signInDemo()
    useSession.getState().signedIn(`mock.${res.user.id}.1`, res.user)
    const me = await http.get<User>("/auth/me")
    expect(me.email).toBe(DEMO_USER.email)
    expect(useSession.getState().accessToken).not.toBe(`mock.${res.user.id}.1`)
  })

  it("offers the identity providers as links through the API", async () => {
    offer({ password: true, oauth: ["google", "github"] })
    renderRoutes(routes, "/signin?returnTo=%2Fexperiments")
    expect(
      await screen.findByRole("link", { name: "Continue with Google" })
    ).toHaveAttribute(
      "href",
      "/api/v1/auth/oauth/google/start?returnTo=%2Fexperiments"
    )
    expect(
      screen.getByRole("link", { name: "Continue with GitHub" })
    ).toHaveAttribute(
      "href",
      "/api/v1/auth/oauth/github/start?returnTo=%2Fexperiments"
    )
    expect(screen.getByLabelText("Email")).toBeInTheDocument()
  })

  it("shows only the providers when passwords are off, and has no sign-up page", async () => {
    offer({ password: false, oauth: ["github"] })
    const { router } = renderRoutes(routes, "/signup?returnTo=%2Fexperiments")
    expect(
      await screen.findByRole("link", { name: "Continue with GitHub" })
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe("/signin")
    expect(router.state.location.search).toBe("?returnTo=%2Fexperiments")
    expect(screen.queryByLabelText("Email")).not.toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "Sign up" })).toBeNull()
  })

  it("says why signing in is needed and how to support the project", async () => {
    offer({ password: false, oauth: ["google", "github"] })
    renderRoutes(routes, "/signin")

    expect(
      await screen.findByText(/every answer is paid out of my own pocket/)
    ).toBeInTheDocument()
    for (const [name, href] of [
      ["Buy me a coffee", "https://ko-fi.com/nachovalladares"],
      ["on GitHub", "https://github.com/iandresfv/docchat"],
      ["sponsors", "https://github.com/sponsors/iandresfv"],
    ] as const) {
      const link = screen.getByRole("link", { name })
      expect(link).toHaveAttribute("href", href)
      expect(link).toHaveAttribute("target", "_blank")
    }
  })

  it.each([
    ["cancelled", "Sign-in was cancelled."],
    [
      "email-in-use",
      "That email already has an account that signs in with a password.",
    ],
    ["something-new", "We couldn't sign you in. Please try again."],
  ])(
    "explains a provider sign-in that came back with %s",
    async (code, text) => {
      offer({ password: false, oauth: ["google"] })
      renderRoutes(routes, `/signin?error=${code}`)
      expect(await screen.findByText(text)).toBeInTheDocument()
    }
  )

  it("shows the name and picture the provider gave in the account menu", async () => {
    const res = await signInDemo()
    const profile: User = {
      ...res.user,
      name: "Ana Soto",
      avatar_url: "https://avatars.githubusercontent.com/u/583231",
    }
    server.use(mock.get("*/api/v1/auth/me", () => HttpResponse.json(profile)))
    renderRoutes(routes, "/documents")
    expect(
      await screen.findByRole("button", { name: "Account menu" })
    ).toHaveTextContent("Ana Soto")
  })

  it("ends the session when the refresh also fails", async () => {
    const res = await signInDemo()
    useSession.getState().signedIn(`mock.${res.user.id}.1`, res.user)
    refreshCookie.clear()
    await expect(http.get("/auth/me")).rejects.toMatchObject({ status: 401 })
    expect(useSession.getState()).toMatchObject({
      status: "anonymous",
      endReason: "expired",
    })
  })
})
