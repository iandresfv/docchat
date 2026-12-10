import type { TitledSlug } from "@/api/errors"
import type { ErrorCode, ErrorParams } from "@/api/types"

import { count, megabytes, param, wait } from "../numbers"

type Worded = Record<ErrorCode, (params: ErrorParams) => string>

/** Problems by code, in the API's own English where it reads well. */
const code: Worded = {
  "invalid-credentials": () => "Invalid email or password.",
  "email-taken": () => "That email is already registered.",
  "too-many-attempts": (p) =>
    `Too many attempts: try again in ${wait(param(p, "retryAfter"))}.`,
  "too-many-messages": (p) =>
    `Too many questions: try again in ${wait(param(p, "retryAfter"))}.`,
  "too-many-uploads": (p) =>
    `Too many uploads: try again in ${wait(param(p, "retryAfter"))}.`,
  "too-many-requests": (p) =>
    `Too many requests: try again in ${wait(param(p, "retryAfter"))}.`,
  "conversation-full": (p) =>
    `This conversation has reached its ${param(p, "limit")} messages: start a new one.`,
  "daily-tokens-spent": (p) =>
    `You have used today's ${count("en", param(p, "limit"))} tokens: come back after midnight UTC.`,
  "monthly-budget-spent": () =>
    "This deployment has spent its monthly model budget: questions resume next month.",
  "file-too-large": (p) =>
    `The file is larger than ${megabytes(param(p, "limit"))}.`,
  "not-a-pdf": () => "The file is not a PDF.",
  "too-many-pages": (p) =>
    `The PDF has ${param(p, "pages")} pages; the limit is ${param(p, "limit")}.`,
  "pdf-unreadable": () => "The file is not a readable PDF.",
  "pdf-without-text": () =>
    "The PDF has no text layer; scanned documents are not supported.",
  "pdf-encrypted": () => "The PDF is password-protected.",
  "storage-full": (p) =>
    `Your documents take ${megabytes(param(p, "used"))} of your ${megabytes(param(p, "limit"))}: delete some to upload this one.`,
  "daily-pages-spent": (p) =>
    `You have uploaded ${count("en", param(p, "used"))} of today's ${count("en", param(p, "limit"))} pages: this one would pass the limit. Come back after midnight UTC.`,
  "deployment-pages-spent": () =>
    "This deployment has indexed all the pages it can today: uploads resume after midnight UTC.",
  "uploads-paused": () =>
    "Uploads are paused for a moment: try again in a few minutes.",
  "model-unavailable": () =>
    "The model or the search is not available right now: try again shortly.",
  "answer-in-progress": () =>
    "Another question in this conversation is being answered: wait for it.",
  "pdf-not-ready": (p) =>
    p.status === "failed"
      ? "The PDF could not be indexed: upload it again."
      : "The PDF is still being indexed: wait until it is ready.",
  "link-invalid": () => "The link is not valid.",
  "link-expired": () => "The link has expired: ask for a new one.",
  "ingestion-failed": () =>
    "This PDF could not be indexed because of a problem on our side, not with the file. Delete it and upload it again in a few minutes: this attempt did not count towards your daily pages.",
}

const titles: Record<TitledSlug, string> = {
  "validation-error": "Check what you entered",
  unauthorized: "You are signed out",
  forbidden: "Not allowed",
  "not-found": "Not found",
  conflict: "Not possible right now",
  "pdf-not-ready": "The document is still being indexed",
  "payload-too-large": "The file is too large",
  "unsupported-media-type": "Only PDF files are accepted",
  "rate-limited": "Too many requests",
  "budget-exceeded": "Limit reached",
  "upstream-unavailable": "Temporarily unavailable",
}

/**
 * The client's English text: the source the other languages follow. No `as const`, so each
 * value types as `string` and `es.tsx` can hold other words under the same keys.
 */
export const en = {
  app: {
    name: "DocChat",
    tagline:
      "Chat with your PDFs — and measure which RAG setup actually works.",
  },
  nav: {
    library: "Library",
    experiments: "Experiments",
    settings: "Settings",
  },
  support: {
    label: "Support DocChat",
    kofi: "Buy me a coffee",
    sponsors: "GitHub Sponsors",
  },
  notFound: {
    title: "Page not found",
    description: "The page you're looking for doesn't exist or was moved.",
    action: "Go to Library",
  },
  routeError: {
    title: "Something went wrong",
    description: "This page failed to load. Reloading usually fixes it.",
    action: "Reload",
  },
  theme: {
    label: "Toggle theme",
    system: "System",
    light: "Light",
    dark: "Dark",
  },
  errors: {
    code,
    titles,
    somethingWentWrong: "Something went wrong",
    unavailable: "Temporarily unavailable",
    onOurSide:
      "The problem is on our side. Try again, and if it keeps happening, mention the request ID.",
    restarting: "The service is busy or restarting. Try again in a minute.",
    network: {
      title: "Can't reach the server",
      detail: "Check your connection and try again.",
    },
    aborted: "Request cancelled",
  },
  upload: {
    tooLarge: "File is larger than 20 MB",
    notPdf: "Only PDF files are accepted",
    limited: "Upload limit reached, try again later",
  },
  shell: {
    primaryNav: "Primary",
    unreachable: "Can't reach DocChat — reconnecting…",
    offline: "You're offline — reconnecting",
    requestId: "Request ID",
  },
  shortcuts: {
    title: "Keyboard shortcuts",
    description: "Work through documents without the mouse.",
    actions: {
      send: "Send message",
      newLine: "New line in the composer",
      focus: "Focus the composer",
      stop: "Stop a streaming answer",
      previous: "Previous conversation",
      next: "Next conversation",
      sidebar: "Toggle the sidebar",
      help: "Show keyboard shortcuts",
    },
  },
  ui: {
    close: "Close",
    loading: "Loading",
    more: "More",
    breadcrumb: "breadcrumb",
    toggleSidebar: "Toggle Sidebar",
    sidebar: "Sidebar",
    sidebarDescription: "Displays the mobile sidebar.",
  },
  time: {
    justNow: "just now",
    minutesAgo: (n: number) => `${n} min ago`,
    hoursAgo: (n: number) => `${n} h ago`,
    daysAgo: (n: number) => `${n} d ago`,
  },
}

export type Messages = typeof en
