import path from "node:path"

import AxeBuilder from "@axe-core/playwright"
import type { Page } from "@playwright/test"

import { expect, test, user } from "./fixtures"

const samplePdf = path.resolve(
  import.meta.dirname,
  "../../src/mocks/assets/sample.pdf"
)

// A browser set to Spanish: "System" picks it with no choice made.
test.use({ locale: "es-CL" })

async function seriousViolations(page: Page, include = "body") {
  const results = await new AxeBuilder({ page })
    .include(include)
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze()
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)
}

async function signIn(page: Page) {
  await page.goto("/signin")
  await page.getByLabel("Correo").fill(user.email)
  await page.getByLabel("Contraseña", { exact: true }).fill(user.password)
  await page.getByRole("button", { name: "Iniciar sesión" }).click()
  await expect(page.getByRole("heading", { name: "Biblioteca" })).toBeVisible()
}

test("follows the browser's Spanish from the first paint", async ({ page }) => {
  await page.goto("/signin")
  await expect(page.locator("html")).toHaveAttribute("lang", "es")
  await expect(
    page.getByRole("heading", { name: "Iniciar sesión" })
  ).toBeVisible()
  expect(await seriousViolations(page)).toEqual([])
})

test("uploads a PDF in Spanish", async ({ page }) => {
  await signIn(page)
  await page.getByRole("button", { name: "Subir PDF" }).first().click()
  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Archivo PDF").setInputFiles(samplePdf)
  await dialog.getByRole("button", { name: "Subir", exact: true }).click()
  await expect(dialog.getByText(/Procesando…/)).toBeVisible()
  expect(await seriousViolations(page, '[role="dialog"]')).toEqual([])
  await dialog.getByRole("button", { name: "Listo" }).click()

  const card = page.getByRole("article").filter({ hasText: "sample.pdf" })
  await expect(card.getByText("listo")).toBeVisible({ timeout: 30_000 })
})

test("keeps English when it is chosen on the sign-in page", async ({
  page,
}) => {
  await page.goto("/signin")
  await page.getByRole("button", { name: "English" }).click()
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible()
  await expect(page.locator("html")).toHaveAttribute("lang", "en")
  await page.reload()
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible()
})
