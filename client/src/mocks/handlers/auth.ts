import { http, HttpResponse } from "msw"

import type { Credentials } from "@/api/types"

import { db, now, persist, refreshCookie, uuid } from "../db"
import {
  API,
  authenticate,
  issueAccessToken,
  latency,
  problem,
  publicUser,
} from "../http"

export const authHandlers = [
  // The mock API has no identity provider to redirect to: passwords only.
  http.get(`${API}/auth/providers`, () =>
    HttpResponse.json({ password: true, oauth: [] })
  ),

  http.post(`${API}/auth/signup`, async ({ request }) => {
    await latency()
    const body = (await request.json()) as Credentials
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(body.email)) {
      return problem(422, "validation-error", "Validation Error", undefined, {
        errors: [
          { loc: ["body", "email"], msg: "value is not a valid email address" },
        ],
      })
    }
    if (body.password.length < 10) {
      return problem(422, "validation-error", "Validation Error", undefined, {
        errors: [
          { loc: ["body", "password"], msg: "Use at least 10 characters." },
        ],
      })
    }
    const email = body.email.toLowerCase()
    if (db().users.some((u) => u.email === email)) {
      return problem(409, "conflict", "Conflict", "email already registered", {
        code: "email-taken",
      })
    }
    const user = {
      id: uuid(),
      email,
      name: null,
      avatar_url: null,
      password: body.password,
      created_at: now(),
    }
    db().users.push(user)
    persist()
    refreshCookie.set(user.id)
    return HttpResponse.json(
      { user: publicUser(user), ...issueAccessToken(user.id) },
      { status: 201 }
    )
  }),

  http.post(`${API}/auth/signin`, async ({ request }) => {
    await latency()
    const body = (await request.json()) as Credentials
    const user = db().users.find(
      (u) =>
        u.email === body.email.toLowerCase() && u.password === body.password
    )
    if (!user) {
      return problem(
        401,
        "unauthorized",
        "Unauthorized",
        "invalid credentials",
        {
          code: "invalid-credentials",
        }
      )
    }
    refreshCookie.set(user.id)
    return HttpResponse.json({
      user: publicUser(user),
      ...issueAccessToken(user.id),
    })
  }),

  http.post(`${API}/auth/refresh`, async () => {
    await latency(100)
    const userId = refreshCookie.get()
    if (!userId || !db().users.some((u) => u.id === userId)) {
      return problem(
        401,
        "unauthorized",
        "Unauthorized",
        "missing refresh token"
      )
    }
    return HttpResponse.json(issueAccessToken(userId))
  }),

  http.post(`${API}/auth/signout`, async () => {
    await latency(100)
    refreshCookie.clear()
    return new HttpResponse(null, { status: 204 })
  }),

  http.delete(`${API}/auth/me`, async ({ request }) => {
    await latency(300)
    const user = authenticate(request)
    if (user instanceof Response) return user
    const data = db()
    const pdfs = new Set(
      data.pdfs.filter((p) => p.user_id === user.id).map((p) => p.id)
    )
    const conversations = new Set(
      data.conversations.filter((c) => c.user_id === user.id).map((c) => c.id)
    )
    data.messages = data.messages.filter(
      (m) => !conversations.has(m.conversation_id)
    )
    data.conversations = data.conversations.filter(
      (c) => !conversations.has(c.id)
    )
    data.pdfs = data.pdfs.filter((p) => !pdfs.has(p.id))
    data.users = data.users.filter((u) => u.id !== user.id)
    persist()
    refreshCookie.clear()
    return new HttpResponse(null, { status: 204 })
  }),

  http.get(`${API}/auth/me`, async ({ request }) => {
    await latency(100)
    const user = authenticate(request)
    return user instanceof Response ? user : HttpResponse.json(user)
  }),
]
