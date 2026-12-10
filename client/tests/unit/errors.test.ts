import { describe, expect, it } from "vitest"

import {
  ApiError,
  describeError,
  parseRetryAfter,
  type Problem,
  toApiError,
} from "@/api/errors"
import { ingestionFailure } from "@/features/library/limits"

describe("toApiError", () => {
  it("maps problem+json to an ApiError with slug and field errors", async () => {
    const res = new Response(
      JSON.stringify({
        type: "https://github.com/iandresfv/docchat/errors/validation-error",
        title: "Validation Error",
        status: 422,
        requestId: "req-1",
        errors: [{ loc: ["body", "email"], msg: "value is not a valid email" }],
      }),
      { status: 422, headers: { "Content-Type": "application/problem+json" } }
    )
    const err = await toApiError(res)
    expect(err.slug).toBe("validation-error")
    expect(err.status).toBe(422)
    expect(err.requestId).toBe("req-1")
    expect(err.fieldError("email")).toBe("value is not a valid email")
  })

  it("reads Retry-After and handles non-json bodies", async () => {
    const res = new Response("oops", {
      status: 429,
      statusText: "Too Many Requests",
      headers: { "Retry-After": "30" },
    })
    const err = await toApiError(res)
    expect(err.retryAfter).toBe(30)
    expect(err.title).toBe("Too Many Requests")
    expect(err.code).toBeUndefined()
    expect(err.params).toEqual({})
  })

  it("keeps the problem's code and params", async () => {
    const res = new Response(
      JSON.stringify({
        type: "https://github.com/iandresfv/docchat/errors/validation-error",
        title: "Unprocessable Content",
        status: 422,
        detail: "The PDF has 250 pages; the limit is 200.",
        code: "too-many-pages",
        params: { pages: 250, limit: 200 },
      }),
      { status: 422, headers: { "Content-Type": "application/problem+json" } }
    )
    const err = await toApiError(res)
    expect(err.code).toBe("too-many-pages")
    expect(err.params).toEqual({ pages: 250, limit: 200 })
  })
})

describe("parseRetryAfter", () => {
  it("returns undefined for missing or invalid values", () => {
    expect(parseRetryAfter(null)).toBeUndefined()
    expect(parseRetryAfter("soon")).toBeUndefined()
  })
})

describe("describeError", () => {
  const problem = (
    status: number,
    slug: string,
    detail?: string,
    coded?: Pick<Problem, "code" | "params">
  ) =>
    new ApiError({
      type: `https://github.com/iandresfv/docchat/errors/${slug}`,
      title: "Reason Phrase",
      status,
      detail,
      requestId: "req-9",
      ...coded,
    })

  it("keeps the API's own words for a 4xx without a code, under a title in words", () => {
    expect(
      describeError(
        problem(429, "budget-exceeded", "Come back after midnight UTC."),
        "en"
      )
    ).toEqual({
      title: "Limit reached",
      detail: "Come back after midnight UTC.",
    })
  })

  it("never shows a 5xx's detail, and gives the request ID instead", () => {
    const text = describeError(problem(500, "internal", "KeyError: 'x'"), "en")
    expect(text.title).toBe("Something went wrong")
    expect(text.detail).toMatch(/on our side/)
    expect(text.requestId).toBe("req-9")
  })

  it("reads a gateway's 502, 503 or 504 as temporary", async () => {
    const res = new Response("<html>Bad Gateway</html>", {
      status: 502,
      statusText: "Bad Gateway",
    })
    const text = describeError(await toApiError(res), "en")
    expect(text.title).toBe("Temporarily unavailable")
    expect(text.detail).toMatch(/Try again in a minute/)
    expect(text.requestId).toBeUndefined()
  })

  it("keeps the API's sentence for an unavailable model or search", () => {
    expect(
      describeError(
        problem(503, "upstream-unavailable", "Try again shortly."),
        "en"
      )
    ).toEqual({
      title: "Temporarily unavailable",
      detail: "Try again shortly.",
    })
  })

  it("has a title for anything that is not an ApiError", () => {
    expect(describeError(new TypeError("x is undefined"), "en")).toEqual({
      title: "Something went wrong",
    })
  })

  it("words a problem from its code and numbers, in either language", () => {
    const tooLong = problem(422, "validation-error", "The PDF has 250…", {
      code: "too-many-pages",
      params: { pages: 250, limit: 200 },
    })
    expect(describeError(tooLong, "en")).toEqual({
      title: "Check what you entered",
      detail: "The PDF has 250 pages; the limit is 200.",
    })
    expect(describeError(tooLong, "es")).toEqual({
      title: "Revisa lo que ingresaste",
      detail: "El PDF tiene 250 páginas; el límite es 200.",
    })
    const quota = problem(429, "budget-exceeded", "You have uploaded…", {
      code: "daily-pages-spent",
      params: { used: 1000, limit: 1000 },
    })
    expect(describeError(quota, "es").detail).toMatch(
      /^Hoy subiste 1\.000 de tus 1\.000 páginas diarias/
    )
  })

  it("never shows the API's English detail to a Spanish reader", () => {
    expect(
      describeError(problem(409, "conflict", "Some English sentence."), "es")
    ).toEqual({ title: "No es posible por ahora", detail: undefined })
    expect(
      describeError(problem(503, "upstream-unavailable", "Try again."), "es")
        .detail
    ).toMatch(/^El servicio está ocupado/)
  })

  it("words a code it does not know as a problem without one", () => {
    const newer = problem(409, "conflict", "From a newer API.", {
      code: "something-new" as Problem["code"],
    })
    expect(describeError(newer, "en").detail).toBe("From a newer API.")
  })

  it("words network failures and cancellations by their kind", () => {
    expect(describeError(ApiError.network(new Error("x")), "es")).toEqual({
      title: "No se puede conectar con el servidor",
      detail: "Revisa tu conexión y vuelve a intentarlo.",
    })
    expect(describeError(ApiError.aborted(), "en")).toEqual({
      title: "Request cancelled",
    })
  })
})

describe("ingestionFailure", () => {
  const failed = {
    error: "The PDF has 312 pages; the limit is 200.",
    error_code: "too-many-pages" as const,
    error_params: { pages: 312, limit: 200 },
  }

  it("words a failed PDF from its code, with the numbers", () => {
    expect(ingestionFailure(failed, "es")).toBe(
      "El PDF tiene 312 páginas; el límite es 200."
    )
    expect(ingestionFailure(failed, "en")).toBe(
      "The PDF has 312 pages; the limit is 200."
    )
  })

  it("keeps the stored English only for English", () => {
    const old = {
      error: "Something odd.",
      error_code: null,
      error_params: null,
    }
    expect(ingestionFailure(old, "en")).toBe("Something odd.")
    expect(ingestionFailure(old, "es")).toBe("Este PDF no se pudo indexar.")
    expect(ingestionFailure({ ...old, error: null }, "es")).toBeNull()
  })
})
