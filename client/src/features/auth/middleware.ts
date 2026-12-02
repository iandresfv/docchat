import { type MiddlewareFunction, redirect } from "react-router"

import { useSession } from "@/stores/session"

import { ensureSession, safeReturnTo } from "./session"

export const requireAuth: MiddlewareFunction = async ({ request }) => {
  await ensureSession()
  if (useSession.getState().status !== "authenticated") {
    const url = new URL(request.url)
    const returnTo = `${url.pathname}${url.search}`
    throw redirect(`/signin?returnTo=${encodeURIComponent(returnTo)}`)
  }
}

export const redirectIfAuthenticated: MiddlewareFunction = async ({
  request,
}) => {
  await ensureSession()
  if (useSession.getState().status === "authenticated") {
    const returnTo = new URL(request.url).searchParams.get("returnTo")
    throw redirect(safeReturnTo(returnTo))
  }
}
