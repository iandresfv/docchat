import { renderHook, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http } from "msw"
import { describe, expect, it } from "vitest"

import { authApi } from "@/api/endpoints/auth"
import { useLanguageSync } from "@/i18n/use-t"
import {
  db,
  DEMO_USER,
  persist,
  SEED_CONVERSATION_IDS,
  SEED_PDF_IDS,
} from "@/mocks/db"
import { problem } from "@/mocks/http"
import { routes } from "@/routes"
import { usePreferences } from "@/stores/preferences"

import { server } from "../msw/server"
import { renderRoutes } from "../utils"

const pdfFile = () =>
  new File(["%PDF-1.7"], "notas.pdf", { type: "application/pdf" })

describe("in Spanish", () => {
  it("signs in with Spanish checks and provider errors", async () => {
    const user = userEvent.setup()
    renderRoutes(routes, "/signin?error=cancelled", { locale: "es" })

    expect(
      await screen.findByText("Se canceló el inicio de sesión.")
    ).toBeInTheDocument()
    await user.click(
      await screen.findByRole("button", { name: "Iniciar sesión" })
    )
    expect(
      await screen.findByText("Ingresa un correo válido.")
    ).toBeInTheDocument()
    expect(screen.getByText("Ingresa tu contraseña.")).toBeInTheDocument()
  })

  it("switches the whole app from Settings, without a reload", async () => {
    await authApi.signin(DEMO_USER)
    const user = userEvent.setup()
    renderHook(() => useLanguageSync())
    renderRoutes(routes, "/settings")

    await user.click(await screen.findByRole("radio", { name: "Español" }))

    expect(
      await screen.findByRole("heading", { level: 1, name: "Ajustes" })
    ).toBeInTheDocument()
    expect(
      screen.getAllByRole("link", { name: "Biblioteca" }).length
    ).toBeGreaterThan(0)
    expect(usePreferences.getState().language).toBe("es")
    await waitFor(() => {
      expect(document.documentElement.lang).toBe("es")
    })
  })

  it("says why a PDF failed, with its numbers", async () => {
    const failed = db().pdfs.find((p) => p.id === SEED_PDF_IDS.scanned)!
    failed.error_code = "too-many-pages"
    failed.error_params = { pages: 312, limit: 200 }
    persist()
    await authApi.signin(DEMO_USER)
    renderRoutes(routes, "/documents", { locale: "es" })

    expect(
      await screen.findByText("El PDF tiene 312 páginas; el límite es 200.")
    ).toBeInTheDocument()
  })

  it("words a refused upload from its code", async () => {
    server.use(
      http.post("*/api/v1/pdfs", () =>
        problem(429, "budget-exceeded", "Budget Exceeded", "English detail", {
          code: "daily-pages-spent",
          params: { used: 1000, limit: 1000 },
        })
      )
    )
    await authApi.signin(DEMO_USER)
    const user = userEvent.setup()
    renderRoutes(routes, "/documents", { locale: "es" })

    await user.click(
      (await screen.findAllByRole("button", { name: "Subir PDF" }))[0]!
    )
    const dialog = await screen.findByRole("dialog")
    await user.upload(within(dialog).getByLabelText("Archivo PDF"), pdfFile())
    await user.click(within(dialog).getByRole("button", { name: "Subir" }))

    expect(
      await within(dialog).findByText(/^Hoy subiste 1\.000 de tus 1\.000/)
    ).toBeInTheDocument()
  })

  it("suggests Spanish questions and words a refused one", async () => {
    server.use(
      http.post("*/api/v1/conversations/:id/messages", () =>
        problem(409, "conflict", "Conflict", "English detail", {
          code: "answer-in-progress",
        })
      )
    )
    usePreferences.setState({ streamAnswers: false })
    await authApi.signin(DEMO_USER)
    const user = userEvent.setup()
    renderRoutes(
      routes,
      `/documents/${SEED_PDF_IDS.report}?c=${SEED_CONVERSATION_IDS.revenue}`,
      { locale: "es" }
    )

    await screen.findByRole("log", { name: "Mensajes" })
    const composer = screen.getByRole("textbox", {
      name: "Pregunta sobre este documento",
    })
    await waitFor(() => {
      expect(composer).toBeEnabled()
    })
    await user.type(composer, "¿Y los riesgos?{Enter}")

    expect(
      await screen.findByText(/^Todavía se está respondiendo otra pregunta/)
    ).toBeInTheDocument()
  })

  it("shows the empty chat's suggestions in Spanish", async () => {
    db().conversations = []
    db().messages = []
    persist()
    await authApi.signin(DEMO_USER)
    renderRoutes(routes, `/documents/${SEED_PDF_IDS.report}`, { locale: "es" })

    expect(
      await screen.findByRole("button", { name: "Resume este documento" })
    ).toBeInTheDocument()
  })

  it("reads the privacy page in Spanish, and back in English", async () => {
    const user = userEvent.setup()
    renderRoutes(routes, "/privacy", { locale: "es" })

    expect(
      await screen.findByRole("heading", { level: 1, name: "Privacidad" })
    ).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Español" })).toHaveAttribute(
      "aria-pressed",
      "true"
    )
    await user.click(screen.getByRole("button", { name: "English" }))
    expect(
      await screen.findByRole("heading", { level: 1, name: "Privacy" })
    ).toBeInTheDocument()
  })
})
