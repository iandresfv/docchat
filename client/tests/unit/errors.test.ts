import { describe, expect, it } from "vitest"

import {
  ApiError,
  describeError,
  parseRetryAfter,
  toApiError,
} from "@/api/errors"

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
  const problem = (status: number, slug: string, detail?: string) =>
    new ApiError({
      type: `https://github.com/iandresfv/docchat/errors/${slug}`,
      title: "Reason Phrase",
      status,
      detail,
      requestId: "req-9",
    })

  it("keeps the API's own words for a 4xx, under a title in words", () => {
    expect(
      describeError(
        problem(429, "budget-exceeded", "Come back after midnight UTC.")
      )
    ).toEqual({
      title: "Limit reached",
      detail: "Come back after midnight UTC.",
    })
  })

  it("never shows a 5xx's detail, and gives the request ID instead", () => {
    const text = describeError(problem(500, "internal", "KeyError: 'x'"))
    expect(text.title).toBe("Something went wrong")
    expect(text.detail).toMatch(/on our side/)
    expect(text.requestId).toBe("req-9")
  })

  it("reads a gateway's 502, 503 or 504 as temporary", async () => {
    const res = new Response("<html>Bad Gateway</html>", {
      status: 502,
      statusText: "Bad Gateway",
    })
    const text = describeError(await toApiError(res))
    expect(text.title).toBe("Temporarily unavailable")
    expect(text.detail).toMatch(/Try again in a minute/)
    expect(text.requestId).toBeUndefined()
  })

  it("keeps the API's sentence for an unavailable model or search", () => {
    expect(
      describeError(problem(503, "upstream-unavailable", "Try again shortly."))
    ).toEqual({
      title: "Temporarily unavailable",
      detail: "Try again shortly.",
    })
  })

  it("has a title for anything that is not an ApiError", () => {
    expect(describeError(new TypeError("x is undefined"))).toEqual({
      title: "Something went wrong",
    })
  })
})
