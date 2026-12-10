import type { Locale } from "@/i18n/locales"
import { messages } from "@/i18n/messages"

import type { ErrorCode, ErrorParams } from "./types"

/** RFC 9457 problem details as returned by the API. */
export interface Problem {
  type: string
  title: string
  status: number
  detail?: string
  instance?: string
  requestId?: string
  errors?: { loc: (string | number)[]; msg: string }[]
  /** The exact reason, on problems written for the user. */
  code?: ErrorCode
  params?: ErrorParams
}

const SLUG_PREFIX = /^.*\/errors\//

/** Error slugs the API emits; `network` and `unknown` are client-side. */
export type ErrorSlug =
  | "validation-error"
  | "unauthorized"
  | "forbidden"
  | "not-found"
  | "conflict"
  | "pdf-not-ready"
  | "payload-too-large"
  | "unsupported-media-type"
  | "rate-limited"
  | "budget-exceeded"
  | "upstream-unavailable"
  | "internal"
  | "network"
  | "aborted"
  | "unknown"

/** The slugs with a title of their own; the rest read as "Something went wrong". */
export type TitledSlug = Exclude<
  ErrorSlug,
  "internal" | "network" | "aborted" | "unknown"
>

export class ApiError extends Error {
  readonly status: number
  readonly slug: ErrorSlug
  readonly title: string
  readonly detail: string | undefined
  readonly code: ErrorCode | undefined
  readonly params: ErrorParams
  readonly requestId: string | undefined
  readonly fieldErrors: Problem["errors"]
  /** Seconds from `Retry-After`, when the server sent it. */
  readonly retryAfter: number | undefined

  constructor(problem: Problem, retryAfter?: number) {
    super(problem.detail ?? problem.title)
    this.name = "ApiError"
    this.status = problem.status
    this.slug = (problem.type.replace(SLUG_PREFIX, "") ||
      "unknown") as ErrorSlug
    this.title = problem.title
    this.detail = problem.detail
    this.code = problem.code
    this.params = problem.params ?? {}
    this.requestId = problem.requestId
    this.fieldErrors = problem.errors
    this.retryAfter = retryAfter
  }

  /** Worded for the user by `describeError`, from its slug. */
  static network(cause: unknown): ApiError {
    const err = new ApiError({
      type: "network",
      title: "Network error",
      status: 0,
    })
    err.cause = cause
    return err
  }

  static aborted(): ApiError {
    return new ApiError({
      type: "aborted",
      title: "Request cancelled",
      status: 0,
    })
  }

  /** Field errors keyed by the last `loc` segment (e.g. `email`). */
  fieldError(field: string): string | undefined {
    return this.fieldErrors?.find((e) => e.loc.at(-1) === field)?.msg
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError
}

/** An error as the user reads it. */
export interface ErrorText {
  title: string
  detail?: string
  /** Shown for failures on the server side, so a report can be traced. */
  requestId?: string
}

/** The language the API writes `detail` in. */
const API_LOCALE: Locale = "en"

/**
 * The detail of a problem the API wrote for the user: worded from its `code`; failing that,
 * the API's own `detail`, but only for a reader of the API's language. A screen never mixes
 * languages: without a code, another language gets the title alone.
 */
export function problemDetail(
  error: ApiError,
  locale: Locale
): string | undefined {
  const worded: Partial<Record<ErrorCode, (p: ErrorParams) => string>> =
    messages[locale].errors.code
  const word = error.code ? worded[error.code] : undefined
  if (word) return word(error.params)
  return locale === API_LOCALE ? error.detail : undefined
}

/**
 * What to tell the user about an error, in `locale`. A 4xx says why, from its code (see
 * `problemDetail`); a 5xx says only that the failure is on the server, because its detail, if
 * any, is not written for them. A gateway's 502, 503 or 504 (a restart, a deploy) reads as
 * temporary.
 */
export function describeError(error: unknown, locale: Locale): ErrorText {
  const t = messages[locale].errors
  if (!isApiError(error)) return { title: t.somethingWentWrong }
  if (error.slug === "network") return { ...t.network }
  if (error.slug === "aborted") return { title: t.aborted }
  if (error.status < 500) {
    const titles: Partial<Record<ErrorSlug, string>> = t.titles
    return {
      title: titles[error.slug] ?? t.somethingWentWrong,
      detail: problemDetail(error, locale),
    }
  }
  if (error.slug === "upstream-unavailable") {
    return {
      title: t.unavailable,
      detail: problemDetail(error, locale) ?? t.restarting,
    }
  }
  if ([502, 503, 504].includes(error.status)) {
    return { title: t.unavailable, detail: t.restarting }
  }
  return {
    title: t.somethingWentWrong,
    detail: t.onOurSide,
    requestId: error.requestId,
  }
}

export function parseRetryAfter(header: string | null): number | undefined {
  if (!header) return undefined
  const seconds = Number(header)
  if (Number.isFinite(seconds)) return Math.max(0, Math.ceil(seconds))
  const date = Date.parse(header)
  return Number.isNaN(date)
    ? undefined
    : Math.max(0, Math.ceil((date - Date.now()) / 1000))
}

export async function toApiError(response: Response): Promise<ApiError> {
  const retryAfter = parseRetryAfter(response.headers.get("Retry-After"))
  const type = response.headers.get("Content-Type") ?? ""
  if (type.includes("json")) {
    try {
      const body = (await response.json()) as Partial<Problem>
      return new ApiError(
        {
          type: body.type ?? "unknown",
          title: body.title ?? response.statusText,
          status: body.status ?? response.status,
          detail: body.detail,
          instance: body.instance,
          requestId:
            body.requestId ?? response.headers.get("X-Request-ID") ?? undefined,
          errors: body.errors,
          code: body.code,
          params: body.params,
        },
        retryAfter
      )
    } catch {
      // fall through to the generic error
    }
  }
  return new ApiError(
    {
      type: response.status >= 500 ? "internal" : "unknown",
      title: response.statusText || "Request failed",
      status: response.status,
      requestId: response.headers.get("X-Request-ID") ?? undefined,
    },
    retryAfter
  )
}
