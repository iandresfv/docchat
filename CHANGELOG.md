# Changelog
All notable changes to this project are documented here. Format: [Keep a Changelog 1.1](https://keepachangelog.com/en/1.1.0/); versioning: [SemVer](https://semver.org/).

## [Unreleased]

## [1.3.0] - 2026-12-10

DocChat in Spanish: every screen, error, date and number follows the language in use, and the API names each problem with a code.

### Added
- Error responses carry a `code` naming the exact reason, such as `too-many-pages`, and `params` with the numbers in the message, so a client can word the error in its own language. `type`, `title` and `detail` are unchanged.
- A failed PDF also carries `error_code` and `error_params`, so the library can say why in the reader's language. PDFs that failed earlier get theirs from their message (migration `0005`).
- The privacy page is also written in Spanish, and it says the language preference is kept in the browser.
- DocChat is available in Spanish. The client follows the browser's language until one is chosen in Settings, on the sign-in page or on the privacy page, and the choice is kept on the device. `?lang=es` opens it in Spanish. Answers already follow the language of each question.

### Changed
- The client keeps its text in a dictionary per language, follows a language preference stored with the theme, and sets `<html lang>` before the first paint.
- The client formats dates and numbers for the language in use: Spanish writes `1,5 MB`, `hace 2 h` and `9 dic 2026`. English output is unchanged.
- Error messages in the client are worded from the error's `code`, and from its kind when the API sends none, so a screen in another language never shows the API's English. A wait past two minutes reads in minutes.
- The app shell (navigation, sidebar, keyboard shortcuts, the offline banner and the error pages) reads its text from the dictionaries, ready for a second language.
- The sign-in and sign-up pages, their form checks and the account menu read their text from the dictionaries; a failed sign-in is worded from the error's code.
- The settings page reads its text from the dictionaries; the theme choices are labelled "System", "Light" and "Dark" for screen readers too.
- The library reads its text from the dictionaries, and a failed PDF says why from its `error_code`.
- The workspace (conversation list, dialogs and PDF viewer) reads its text from the dictionaries, and the default conversation title follows the language in use.
- The chat reads its text from the dictionaries. An exported conversation is written in the language in use, and its file name keeps accented letters as their base letter.
- The experiments page reads its text from the dictionaries, including the description of each known arm.

## [1.2.0] - 2026-12-10

Ways to support the public instance, and a sign-in page that says why an account is needed.

### Added
- A "Support DocChat" menu above the account menu in the sidebar links to Ko-fi and GitHub Sponsors, and `.github/FUNDING.yml` adds both to the repository's Sponsor button.
- The sign-in page says why an account is needed (the daily limits that keep the AI budget from being drained) and what the data is used for, links the source code, Ko-fi and GitHub Sponsors, and the README links the public instance.

## [1.1.0] - 2026-12-09

The public deployment: the whole stack on one server behind a Cloudflare Tunnel, sign-in with Google and GitHub, and limits that keep a public site within budget.

### Added
- With the repository variable `SITE_URL` set, the `release` workflow waits until the public site answers ready with the new version, so a deploy that failed shows up on the release.
- `deploy/compose/prod/`: the whole stack on one server with Docker Compose, behind a Cloudflare Tunnel and with no port open. `deploy.sh` backs up, migrates, starts a version and returns to the previous one if it does not become healthy; `update.sh`, on a systemd timer, deploys each new GitHub release; `backup.sh` and `restore.sh` keep daily database dumps. Its README is the runbook.
- Each release also publishes the client image, `ghcr.io/<owner>/docchat-client`, for amd64 and arm64.
- Upload quotas: `USER_DAILY_PAGES` (1,000) and `GLOBAL_DAILY_PAGES` (5,000) bound the pages sent to the embeddings provider per UTC day, per user and for everyone (`429 budget-exceeded` with `Retry-After`), and `USER_STORAGE_BYTES` (200 MB) bounds what a user keeps (`409`). Pages count when an upload is accepted, so deleting a PDF gives none back. The upload dialog shows the API's message for each.
- The client can delete the account from Settings, links a `/privacy` page from the sign-in page and from Settings, and says under the composer that answers come from an AI model and can be wrong.
- `DELETE /api/v1/auth/me` deletes the account and everything in it: PDFs with their files and vectors, conversations, scores and sessions. What its answers cost stays in the usage ledger, without the account, so the monthly cap still counts it.
- **Sign-in with Google and GitHub.** `GET /api/v1/auth/oauth/{provider}/start` sends the browser to the provider and its callback signs the user in, creating the account on a first visit, with `state`, PKCE and, for Google, a validated ID token. Only an email the provider has verified is accepted; accounts are keyed by the provider's own id, and a second provider with the same verified email joins the same account. The user's name and picture URL are kept and returned by `/auth/me`; the provider's token is not stored. `GET /api/v1/auth/providers` tells the client which methods to show. A provider is on once its `GOOGLE_`/`GITHUB_` client id and secret are set, with `PUBLIC_BASE_URL` (and `API_PUBLIC_URL` when the API has a host of its own) naming the public origins.
- `AUTH_PASSWORD_ENABLED=false` turns off sign-up and sign-in with a password, for a public deployment where every account must come from a provider.
- The client's sign-in page offers the providers the API lists, and the account menu shows the user's name and picture.

### Changed
- The client's nginx sends a Content-Security-Policy (scripts, styles and requests from its own origin; pictures also from the Google and GitHub avatar hosts) and `Strict-Transport-Security`, and lets only the app itself frame `/api/`. The theme script moved out of `index.html` so no inline script is needed.

### Security
- An answer's Markdown no longer renders images: an image would make the browser fetch an address the model wrote, which an instruction planted in a PDF could fill with the conversation. The alt text is shown instead.
- `/ready` answers from a result up to five seconds old, run once for every caller in that window, so a flood of requests to this public probe reaches the database, Redis and the stores once every few seconds.
- Production now refuses to start with a `PUBLIC_BASE_URL` that is not `https://`, or with no sign-in method enabled.

### Fixed
- Deleting a conversation or a PDF gave back the tokens and the cost of its answers, so the daily token budget and the monthly cap could be reset by deleting. Both are now read from an append-only usage ledger (`usage_events`, migration `0003`, filled from the answers that exist), which a delete does not shorten.
- The limit on sign-in attempts counted every visitor behind a reverse proxy as one client, so a handful of requests could lock everyone out. It now uses the client address, read from `X-Forwarded-For` when the peer is in `TRUSTED_PROXIES`, like the limit on every other request.
- The sign-in form flagged the empty email field as soon as it lost focus, so choosing Google or GitHub showed an error on a field that was never needed. Empty fields are now flagged when the form is submitted; what was typed is still checked on leaving the field.
- A PDF whose ingestion failed still counted towards the day's page limits, though nothing was indexed. A failure now gives its pages back, with a second ledger row that negates the first, dated like it and written once however often the PDF fails (`usage_events.pdf_id`, migration `0004`); an upload undone because the task queue was down gives them back too.
- With the local-directory storage, deleting the last PDF of an account left an empty folder named after it. A folder now goes with its last file.
- The privacy page did not say that daily database backups keep deleted data for up to seven days, nor that the page counts of uploads stay in the usage records.
- A PDF whose ingestion failed showed the raw error of the service behind it, such as the embeddings provider's billing message. The library now shows a sentence written for the user: why the file cannot be indexed, or that the failure is on the server's side and the attempt did not count. The exception goes to the log (`ingestion.failed`), and a PDF's `error` is no longer `ClassName: message`.
- The client showed HTTP reason phrases as error titles ("Bad Gateway", "Internal Server Error"). Errors now read in words: a 5xx says the problem is on the server and shows its request ID, never its detail, and a gateway's 502, 503 or 504 reads as temporary. A refused upload shows the API's reason, so an unreadable PDF no longer reads as one with too many pages.
- An upload refused because the task queue was unreachable answered with the broker's own error. It now says to try again in a few minutes, and logs the error.

## [1.0.0] - 2026-12-02

First public release: the complete application, its deployment and its evaluation.

### Added
- **Accounts.** Sign-up and sign-in return a 15-minute access JWT and set a rotating refresh token in an `HttpOnly`, `SameSite=Lax` cookie scoped to `/api/v1/auth`; presenting a used refresh token revokes every token from that sign-in. Sign-out ends one session or all of them. A failed sign-in answers the same, and takes as long, whether the email exists or not.
- **PDF library.** `POST /api/v1/pdfs` checks the bytes, the size and the page count, stores the file in an S3-compatible store (Garage, AWS S3, Cloudflare R2) or a local directory, and answers `202` with the PDF `pending`. The list pages through the caller's PDFs with a status filter and conversation counts; the detail carries an expiring download link; deleting removes the vectors, the file and the conversations.
- **Ingestion worker.** A Celery worker extracts each page's text with pypdf, splits it into overlapping chunks that never cross a page, embeds them with Voyage AI and writes them to the vector store. Upstream failures that may pass are retried with exponential backoff and full jitter; a PDF that cannot be read fails at once with a reason the user sees. Delivery is at-least-once, and running an ingestion again replaces its previous result.
- **Vector stores.** pgvector by default (chunks in Postgres with an HNSW cosine index) and Pinecone serverless as an alternative (`VECTOR_STORE=pinecone`), behind one port and the same contract tests.
- **Chat.** A LangGraph graph condenses a follow-up into a standalone question, retrieves the PDF's chunks by similarity or MMR, and answers from page-tagged excerpts citing `[p.N]`, with the end of the history as a prompt-cache breakpoint. `POST /api/v1/conversations/{id}/messages` returns the answer with its sources, token usage, cost and latency; `.../messages/stream` streams `message_start`, `sources`, `delta`…, `usage` and `message_end` as Server-Sent Events. A client that disconnects stops the model call and keeps the partial answer.
- **Memory strategies.** `buffer` (the newest history within a token budget), `window_6` (the last three turns) and `summary` (a rolling summary refreshed every four turns, plus the turns after it).
- **Experiments.** Each new conversation gets an LLM, retriever and memory arm by ε-greedy selection per axis, or the arms the user pins. Thumbs on answers, with an optional comment, feed `GET /api/v1/experiments/summary` per combination and per arm.
- **Cost and abuse guardrails.** A token bucket on every `/api` request, atomic in Redis through a Lua script, with `X-Forwarded-For` believed only from `TRUSTED_PROXIES`; limits on sign-in attempts, uploads and questions; a per-user daily token budget and a global monthly USD cap (`429 budget-exceeded`). `GET /api/v1/usage/me` reports the caller's tokens and cost today and this month.
- **Observability.** One Langfuse trace per answer, with its condense, retrieve and generate steps, grouped into a session per conversation and carrying thumbs as scores. Prometheus metrics for HTTP, tokens, cost, latency, time to first token, retrieval, ingestion, scores and budget rejections, and an optional Prometheus and Grafana component with two dashboards. Every response carries an `X-Request-ID` that also tags its log lines.
- **Errors and contract.** Every error is an RFC 9457 problem with a stable slug and the request id. The OpenAPI document is exported to `api/docs/openapi.json`, and a contract test fails when it drifts.
- **Evaluation.** A golden set of 35 questions over the sample PDF: `make eval-retrieval` reports hit@k, MRR and nDCG@k per retriever arm and fails below its thresholds; `make eval-judge` has Claude grade the answers' faithfulness and relevancy.
- **Client.** A React SPA: the PDF library with live ingestion status; a three-pane workspace (conversations, chat, PDF viewer) that adapts to tablets and phones; streaming answers with source chips and inline citations; thumbs; an experiments dashboard; settings with usage. A mock API mode (`pnpm dev:mock`) serves the whole contract from MSW.
- **Command line.** `docchat` migrates the database, ingests and re-ingests PDFs, asks questions, seeds demo experiments and runs the evaluations.
- **Deployment.** One non-root API image runs both the API and the worker; the client image is an unprivileged nginx. A Kustomize base with a `dev` overlay (minikube through Tilt, with live reload) and a `prod` overlay (ingress with TLS and SSE-friendly timeouts, HPA, PodDisruptionBudget, pinned images, an External Secrets example). Migrations run as a Job, and pods wait for the schema before they start. Docker Compose runs the dependencies without a cluster.
- **Automation.** CI lints, type-checks, tests and builds each app when it changes, and validates every overlay with kubeconform; Playwright with axe runs nightly; a version tag publishes the API image for amd64 and arm64 and a GitHub Release from this changelog.

[Unreleased]: https://github.com/iandresfv/docchat/compare/v1.3.0...HEAD
[1.3.0]: https://github.com/iandresfv/docchat/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/iandresfv/docchat/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/iandresfv/docchat/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/iandresfv/docchat/releases/tag/v1.0.0
