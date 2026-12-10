import type { ReactNode } from "react"

import type { TitledSlug } from "@/api/errors"
import type { ErrorCode, ErrorParams, FinishReason } from "@/api/types"

import { count, megabytes, param, wait } from "../numbers"
import { plural } from "../plural"

type Worded = Record<ErrorCode, (params: ErrorParams) => string>

/** How the sign-in page renders the links of its support lines. */
export interface SupportLinks {
  github: (text: string) => ReactNode
  sponsors: (text: string) => ReactNode
  /** The last word and its emoji, kept on one line. */
  ending: (word: string, emoji: string) => ReactNode
}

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
  auth: {
    signin: {
      title: "Sign in",
      description: "Welcome back. Sign in to your documents.",
      submit: "Sign in",
      switchText: "Don't have an account?",
      switchLink: "Sign up",
    },
    signup: {
      title: "Create an account",
      description: "Upload PDFs and ask cited questions about them.",
      submit: "Create account",
      switchText: "Already have an account?",
      switchLink: "Sign in",
    },
    providersOnly: "Use your Google or GitHub account. No password needed.",
    loadingMethods: "Loading sign-in options",
    or: "or",
    continueWith: (provider: string) => `Continue with ${provider}`,
    email: "Email",
    emailPlaceholder: "you@example.com",
    password: "Password",
    confirmPassword: "Confirm password",
    showPassword: "Show password",
    hidePassword: "Hide password",
    invalidEmail: "Enter a valid email address.",
    passwordRequired: "Enter your password.",
    passwordTooShort: "Use at least 10 characters.",
    passwordsDiffer: "Passwords don't match.",
    invalidCredentials: "Invalid email or password.",
    emailTaken: "An account with this email already exists.",
    signinFailed: "We couldn't sign you in. Please try again.",
    signupFailed: "We couldn't create your account. Please try again.",
    tooManyAttempts: (seconds: number) =>
      `Too many attempts, try again in ${seconds} s`,
    /** Why a provider sign-in came back to this page (`?error=`, set by the API). */
    providerErrors: {
      cancelled: "Sign-in was cancelled.",
      "email-not-verified":
        "That account has no verified email. Verify it with the provider and try again.",
      "email-in-use":
        "That email already has an account that signs in with a password.",
      "rate-limited": "Too many attempts. Wait a minute and try again.",
    } as Partial<Record<string, string>>,
    why: (privacy: ReactNode) => (
      <>
        DocChat is free, and every answer is paid out of my own pocket. Signing
        in lets me set fair daily limits so no one drains the AI budget. Your
        data is only used to run the app: never sold, never used for ads. More
        in {privacy}.
      </>
    ),
    privacy: "Privacy",
    mockHint: "Mock API · sign in with",
    coffeeQuestion: "Did DocChat save you from reading 200 pages?",
    codeLine: (l: SupportLinks) => (
      <>
        Did the code impress you? It&apos;s all {l.github("on GitHub")}, and{" "}
        {l.sponsors("sponsors")} keep it {l.ending("alive", "🌚")}
      </>
    ),
    accountMenu: "Account menu",
    signOut: "Sign out",
    sessionExpired: "Session expired",
    accountDeleted: "Your account was deleted",
  },
  settings: {
    appearance: "Appearance",
    theme: "Theme",
    themeHint: "System follows your operating system setting.",
    language: "Language",
    languageHint: "System follows your browser's language.",
    chat: "Chat",
    streamAnswers: "Stream answers by default",
    streamHint:
      "Show tokens as they arrive. You can still toggle it per conversation.",
    showUsage: "Show token usage under answers",
    showUsageHint: "Latency, tokens in/out and cost of each answer.",
    usage: "Usage",
    usageDescription: "Tokens and cost of your answers.",
    usageFailed: "Couldn't load usage.",
    today: "Today",
    month: "This month",
    tokens: "Tokens",
    messages: "Messages",
    cost: "Cost",
    dailyBudget: (used: string, limit: string) =>
      `Daily budget ${used} / ${limit} tokens`,
    account: "Account",
    signOutEverywhere: "Sign out everywhere",
    deleteAccount: "Delete account",
    deleteHint: (link: ReactNode) => (
      <>
        Deletes your documents, conversations and scores for good. See {link}.
      </>
    ),
    deleteHintLink: "what DocChat keeps",
    deleteTitle: "Delete your account?",
    deleteDescription:
      "Every document, conversation and score in it is deleted, and you are signed out everywhere. This cannot be undone.",
    shortcutsHint: "Press ? anywhere to see these.",
  },
  library: {
    documents: (n: number) =>
      `${n} ${plural("en", n, { one: "document", other: "documents" })}`,
    view: "View",
    gridView: "Grid view",
    tableView: "Table view",
    upload: "Upload PDF",
    loadFailed: "Couldn't load your documents.",
    emptyTitle: "No documents yet",
    emptyDescription: "Upload a PDF to start asking questions about it.",
    isReady: (name: string) => `${name} is ready`,
    columns: {
      name: "Name",
      status: "Status",
      pages: "Pages",
      size: "Size",
      created: "Created",
      actions: "Actions",
    },
    /** Shown with `capitalize`, so they stay lower case here. */
    status: {
      pending: "pending",
      processing: "processing",
      ready: "ready",
      failed: "failed",
    },
    pages: (n: number) =>
      `${n} ${plural("en", n, { one: "page", other: "pages" })}`,
    conversations: (n: number) =>
      `${n} ${plural("en", n, { one: "conversation", other: "conversations" })}`,
    created: (when: string) => `created ${when}`,
    /** A failed PDF whose reason came without a code, in a language other than the API's. */
    failedGeneric: "This PDF could not be indexed.",
    retryIngestion: "Retry ingestion",
    deleteTitle: "Delete document?",
    deleteDescription: (name: string, conversations?: number) =>
      `Delete “${name}” and its ${
        conversations === undefined
          ? "conversations"
          : `${conversations} ${plural("en", conversations, { one: "conversation", other: "conversations" })}`
      }? This cannot be undone.`,
    deleted: "Deleted",
    uploadDialog: {
      title: "Upload PDF",
      retry: (name: string) => `Re-upload “${name}” to retry ingestion.`,
      description: "Add a document to ask questions about it.",
      drop: "Drop a PDF here or",
      choose: "Choose file",
      limits: "PDF only · up to 20 MB · up to 200 pages",
      file: "PDF file",
      removeFile: "Remove file",
      uploading: "Uploading",
      ready: (pages: number) => `Ready — ${pages} pages indexed.`,
      failed: (reason: string | null) =>
        reason ? `Ingestion failed: ${reason}` : "Ingestion failed.",
      processing: "Processing… you can close this dialog, ingestion continues.",
      done: "Done",
      open: "Open document",
      submit: "Upload",
    },
  },
  workspace: {
    /** The API's default title, "Conversation N", shown in the language in use. */
    defaultTitle: (n: number) => `Conversation ${n}`,
    newConversation: "New conversation",
    emptyTitle: "No conversations yet",
    emptyDescription: "Start one to ask about this PDF.",
    start: "Start a conversation",
    conversations: "Conversations",
    messages: (n: number) =>
      `${n} ${plural("en", n, { one: "message", other: "messages" })}`,
    titleLabel: "Conversation title",
    rename: "Rename",
    pin: "Pin to a combination…",
    renamed: "Renamed",
    deleted: "Deleted",
    deleteTitle: "Delete conversation?",
    deleteDescription: (title: string) =>
      `“${title}” and its messages will be deleted. This cannot be undone.`,
    pinTitle: "New pinned conversation",
    pinDescription:
      "Pinned conversations use exactly this combination and are excluded from the experiment summary by default.",
    axes: { llm: "LLM", retriever: "Retriever", memory: "Memory" },
    choose: {
      llm: "Choose llm",
      retriever: "Choose retriever",
      memory: "Choose memory",
    },
    create: "Create",
    pinned: "Pinned combination",
    showConversations: "Show conversations",
    showDocument: "Show document",
    notFound: "Document not found",
    notFoundDescription: "It may have been deleted.",
    backToLibrary: "Back to Library",
    skipToComposer: "Skip to composer",
    chat: "Chat",
    document: "Document",
    history: "History",
    panel: (title: string) => `${title} panel`,
    viewer: {
      pageNavigation: "Page navigation",
      previousPage: "Previous page",
      nextPage: "Next page",
      page: "Page",
      openInNewTab: "Open in new tab",
      hide: "Hide document",
      loadFailed: "Couldn't load the document",
      expired: "The download link may have expired.",
      frameTitle: (name: string) => `PDF: ${name}`,
    },
  },
  chat: {
    notice: {
      failed: "Ingestion failed — re-upload the file",
      processing: "This document is still processing",
      rateLimited: (seconds: number) =>
        `Rate limited — try again in ${seconds} s`,
    },
    answerStarted: "Answer started",
    answerComplete: "Answer complete",
    thisDocument: "this document",
    renameConversation: "Rename conversation",
    conversationActions: "Conversation actions",
    exportMarkdown: "Export as Markdown",
    streamAnswers: "Stream answers",
    stream: "Stream",
    askAbout: (name: ReactNode) => <>Ask anything about {name}</>,
    suggestions: [
      "Summarize this document",
      "What are the key findings?",
      "List the main sections",
    ],
    composer: {
      label: "Ask about this document",
      placeholder: "Ask about this document…",
      stop: "Stop generating",
      send: "Send message",
      keys: "Enter to send · Shift+Enter for a new line · ",
      disclaimer:
        "Answers come from an AI model and can be wrong: check the cited pages.",
    },
    tryAgainIn: (seconds: number) => `You can try again in ${seconds} s.`,
    partial: {
      client_disconnect: "Stopped",
      error: "Interrupted",
      max_tokens: "Truncated at the output limit",
    } as Partial<Record<FinishReason, string>>,
    answer: "DocChat answer",
    answerGenerating: "DocChat answer (generating)",
    generating: "Generating",
    generatingAnswer: "Generating answer",
    noAnswer: "No answer was generated.",
    copy: "Copy answer",
    copied: "Copied",
    tokensInOut: (input: string, output: string) =>
      `${input} in / ${output} out`,
    openPage: (page: number) => `Open page ${page}`,
    page: (page: number) => `Page ${page}`,
    similarity: (score: string) => `similarity ${score}`,
    sources: "Sources",
    messages: "Messages",
    today: "Today",
    yesterday: "Yesterday",
    jumpToLatest: "Jump to latest",
    score: {
      group: "Rate this answer",
      good: "Good answer",
      bad: "Bad answer",
      whatWasGood: "What was good?",
      whatWentWrong: "What went wrong?",
      optional: "(optional)",
      placeholder: "Add a comment…",
      skip: "Skip",
      save: "Save",
    },
    /** The Markdown export: who said each turn, and the cited pages. */
    export: {
      you: "You",
      sources: "Sources",
      fileName: "conversation",
    },
  },
  experiments: {
    description:
      "Every new conversation is assigned an LLM, a retriever and a memory strategy. Ratings on answers feed back into the choice (ε-greedy, ε = 0.2).",
    includePinned: "Include pinned conversations",
    updated: (when: string) => `Updated ${when}`,
    refresh: "Refresh",
    loadFailed: "Couldn't load the experiment summary.",
    emptyTitle: "No ratings yet",
    emptyDescription: "Rate a few answers in a conversation to compare setups.",
    goToLibrary: "Go to Library",
    meanPerComponent: "Mean rating per component",
    combinations: "Combinations",
    dimmed: "Rows with fewer than 5 ratings are dimmed.",
    components: "Components",
    enabled: "enabled",
    disabled: "disabled",
    noRatings: "No ratings for this axis yet.",
    barLabel: (arm: string, mean: string, ratings: number) =>
      `${arm}, mean ${mean} from ${ratings} ratings`,
    mean: (mean: string) => `mean ${mean}`,
    needsMoreRatings: "needs more ratings",
    columns: {
      conversations: "Conversations",
      scores: "Ratings",
      mean: "Mean",
    },
    startPinned: "Start pinned conversation",
    startPinnedWith: (llm: string, retriever: string, memory: string) =>
      `Start pinned conversation with ${llm}, ${retriever}, ${memory}`,
    uploadFirst: "Upload a PDF and wait until it's ready first.",
    chooseDocument: "Choose a document",
    start: "Start",
    /**
     * Arm descriptions by id, for languages other than the API's. An arm missing here shows the
     * API's English description.
     */
    arms: {} as Partial<Record<string, string>>,
  },
  common: {
    retry: "Retry",
    cancel: "Cancel",
    delete: "Delete",
    actionsFor: (name: string) => `Actions for ${name}`,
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
