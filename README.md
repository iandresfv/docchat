# DocChat

Chat with your PDFs — and measure which RAG setup actually works.

A multi-tenant web app where you upload PDFs and hold cited conversations about
them. Every conversation is assigned an `(llm, retriever, memory)` combination;
thumbs on answers feed back into that choice, so the app measures which
retrieval-augmented generation setup performs best.

**Try it at [docchat.app](https://docchat.app)**: sign in with Google or GitHub.

<p align="center">
  <a href="https://github.com/iandresfv/docchat/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/iandresfv/docchat/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://www.python.org/"><img alt="Python" src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white"></a>
  <a href="https://fastapi.tiangolo.com/"><img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white"></a>
  <a href="https://langchain-ai.github.io/langgraph/"><img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-RAG-1C3C3C?logo=langchain&logoColor=white"></a>
  <a href="https://www.anthropic.com/claude"><img alt="Claude" src="https://img.shields.io/badge/LLM-Claude_Haiku_5.5-D97757?logo=anthropic&logoColor=white"></a>
  <a href="https://www.typescriptlang.org/"><img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-6.0-3178C6?logo=typescript&logoColor=white"></a>
  <a href="https://react.dev/"><img alt="React" src="https://img.shields.io/badge/React-19.3-61DAFB?logo=react&logoColor=black"></a>
  <a href="https://opensource.org/licenses/MIT"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-yellow.svg"></a>
</p>

<p align="center">
  <img src="assets/screenshots/workspace-streaming.png" alt="Workspace: conversations, a streaming answer with page citations, and the PDF open on the cited page" width="100%">
</p>

<p align="center">
  <img src="assets/screenshots/library.png" alt="Library with ingestion status per document" width="32%">
  <img src="assets/screenshots/experiments.png" alt="Experiments dashboard comparing LLM, retriever and memory arms" width="32%">
  <img src="assets/screenshots/workspace-dark.png" alt="Workspace in dark mode" width="32%">
</p>

## Features

- **Cited answers** — every answer lists its sources; `[p.7]` markers become
  chips that open the PDF on that page, with the retrieved snippet on hover
- **Streaming** — tokens over Server-Sent Events, sources before text; Stop
  (or `Esc`) keeps the partial answer
- **Asynchronous ingestion** — uploads are validated and queued; a worker
  extracts, chunks, embeds and indexes each PDF, retrying transient failures
  with jittered backoff, while the library shows `pending → processing → ready | failed`
- **History-aware conversations** — follow-ups are condensed into standalone
  questions; three memory strategies decide how much history the model sees
- **Experiments as a feature** — each conversation gets an LLM, retriever and
  memory arm (ε-greedy); per-answer thumbs aggregate into a dashboard
- **Cost and abuse guardrails** — a token bucket on every request, a per-user
  question rate and daily token budget, and a global monthly USD cap
- **Observability** — one Langfuse trace per answer, grouped by conversation,
  with thumbs as scores; Prometheus metrics and two Grafana dashboards
- **Offline evaluation** — a golden set scored per retriever arm (hit@k, MRR,
  nDCG) and an LLM judge for faithfulness and relevancy
- **Accessible and responsive** — WCAG 2.2 AA targets, axe-checked; three panes
  on desktop, sheets on tablets, tabs on phones; light and dark
- **English and Spanish** — the interface follows the browser's language until
  one is chosen; answers follow the language of each question

## Architecture

```mermaid
flowchart LR
    spa["React SPA"] -- "JSON + SSE /api/v1" --> api["API<br/>FastAPI + LangGraph"]
    api --> pg[("PostgreSQL<br/>+ pgvector")]
    api --> redis[("Redis<br/>limits + queue")]
    api --> s3[("Garage<br/>S3-compatible")]
    redis -- "ingestion tasks" --> worker["Worker<br/>Celery"]
    worker --> s3
    worker --> pg
    api -- "generate" --> claude["Claude"]
    api -- "embed query" --> voyage["Voyage AI"]
    worker -- "embed chunks" --> voyage
    api -. "traces" .-> langfuse["Langfuse"]
    prometheus["Prometheus"] -. "scrapes /metrics" .-> api
    prometheus -.-> worker
```

**Ingesting a PDF.** The upload is checked by its bytes and page count, stored
in object storage and recorded as `pending`; the API answers `202` and queues a
task. The worker extracts the text with pypdf, splits it into page-aware
chunks, embeds them with Voyage and writes them to the vector store. A transient
failure is retried; anything else marks the PDF `failed` with a reason the user
sees.

**Answering a question.** Every request passes the request-id, CORS, token
bucket and body-size middleware. The question then passes the budget checks
and is stored; the conversation's memory arm shapes the history. A LangGraph
state graph runs `condense → retrieve → generate`: follow-ups are rewritten into
a standalone question, the retriever searches only that PDF's chunks (the MMR
arms re-rank them for diversity), and Claude answers from those excerpts with a cached prompt
prefix. The answer streams as `message_start → sources → delta… → usage →
message_end` and is saved with its tokens, cost and trace id.

**Layers.** Routers validate and delegate; services orchestrate repositories
and ports; `rag/` holds the graph and depends on neither HTTP nor SQL. The
vector store, object storage, task queue and PDF extractor sit behind ports, so
the tests run on in-memory and local adapters, and Pinecone or AWS S3 are a
configuration switch away. The client is organised by feature,
with one HTTP layer that handles the bearer token, a single-flight refresh on
`401` and RFC 9457 errors. Auth follows RFC 9700: a short-lived access JWT kept
in memory and a rotating `HttpOnly` refresh cookie whose reuse revokes the
whole sign-in.

**Design choices.**

- *Only ingestion is queued.* Indexing a long PDF takes minutes and must
  survive a restart, so it runs in a worker with at-least-once delivery. An
  answer is a token stream the user is waiting for; queueing it would add a hop
  and a failure mode for nothing.
- *A state graph, not an agent.* The steps are known in advance, so a fixed
  `condense → retrieve → generate` graph keeps latency, cost and failures
  predictable, and each step shows up on its own in the trace.
- *Ports only where a vendor can change.* The vector store, object storage,
  queue and PDF extractor have one; the model does not, because LangChain's
  chat model interface already is that seam.
- *Postgres is the source of truth.* Messages, usage and scores live in SQL;
  memory and the experiment summary are computed from them, and the budgets
  from a usage ledger that deleting a conversation does not shorten.

## Tech stack

### Backend — `api/`

|                                                                         | Technology                                                                                     | Role                                           |
| ----------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| <img src="https://cdn.simpleicons.org/python/3776AB" width="18">        | [Python 3.13](https://www.python.org/) + [uv](https://docs.astral.sh/uv/)                      | Language and packaging                         |
| <img src="https://cdn.simpleicons.org/fastapi/009688" width="18">       | [FastAPI](https://fastapi.tiangolo.com/)                                                       | Async HTTP + SSE, OpenAPI contract             |
| <img src="https://cdn.simpleicons.org/langchain/1C3C3C" width="18">     | [LangChain](https://www.langchain.com/) + [LangGraph](https://langchain-ai.github.io/langgraph/) | RAG graph: condense → retrieve → generate     |
| <img src="https://cdn.simpleicons.org/anthropic/191919" width="18">     | [Claude](https://www.anthropic.com/claude) + [Voyage AI](https://www.voyageai.com/)            | Generation and embeddings                      |
| <img src="https://cdn.simpleicons.org/postgresql/4169E1" width="18">    | [PostgreSQL 18](https://www.postgresql.org/) + [pgvector](https://github.com/pgvector/pgvector) | Relational data and default vector store      |
|                                                                         | [SQLAlchemy 2](https://www.sqlalchemy.org/) + [Alembic](https://alembic.sqlalchemy.org/)       | Async ORM and schema migrations                |
|                                                                         | [Pinecone](https://www.pinecone.io/)                                                           | Managed vector store (alternate adapter)       |
|                                                                         | [Garage](https://garagehq.deuxfleurs.fr/)                                                      | S3-compatible storage for uploaded PDFs        |
| <img src="https://cdn.simpleicons.org/redis/FF4438" width="18">         | [Redis 8](https://redis.io/) + [Celery](https://docs.celeryq.dev/)                             | Ingestion queue, rate limits                   |
|                                                                         | [Langfuse](https://langfuse.com/)                                                              | LLM tracing and scores                         |
| <img src="https://cdn.simpleicons.org/prometheus/E6522C" width="18">    | [Prometheus](https://prometheus.io/) + [Grafana](https://grafana.com/)                         | Metrics: latency, tokens, cost, ratings        |
| <img src="https://cdn.simpleicons.org/kubernetes/326CE5" width="18">    | [Kubernetes](https://kubernetes.io/) + [Kustomize](https://kustomize.io/) + [Tilt](https://tilt.dev/) | Deployment and local dev loop          |

### Frontend — `client/`

|                                                                       | Technology                                                                                    | Role                                          |
| --------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------- |
| <img src="https://cdn.simpleicons.org/react/61DAFB" width="18">       | [React 19](https://react.dev/) + [React Compiler](https://react.dev/learn/react-compiler)     | UI runtime, automatic memoisation             |
| <img src="https://cdn.simpleicons.org/typescript/3178C6" width="18">  | [TypeScript 6](https://www.typescriptlang.org/)                                               | Strict static typing                          |
| <img src="https://cdn.simpleicons.org/vite/646CFF" width="18">        | [Vite 8](https://vite.dev/)                                                                   | Dev server and bundler                        |
| <img src="https://cdn.simpleicons.org/reactrouter/CA4245" width="18"> | [React Router 8](https://reactrouter.com/) (data mode)                                        | Routing, auth middleware, lazy routes         |
| <img src="https://cdn.simpleicons.org/reactquery/FF4154" width="18">  | [TanStack Query](https://tanstack.com/query)                                                  | Server state, polling, optimistic updates     |
|                                                                       | [Zustand](https://zustand.docs.pmnd.rs/)                                                      | Session, preferences and streaming drafts     |
| <img src="https://cdn.simpleicons.org/tailwindcss/06B6D4" width="18"> | [Tailwind CSS 4](https://tailwindcss.com/)                                                    | Styling and design tokens                     |
| <img src="https://cdn.simpleicons.org/shadcnui/000000" width="18">    | [shadcn/ui](https://ui.shadcn.com/) + [Base UI](https://base-ui.com/)                         | Accessible UI primitives                      |
|                                                                       | [react-hook-form](https://react-hook-form.com/) + [Zod 4](https://zod.dev/)                   | Forms and validation                          |
|                                                                       | [eventsource-parser](https://github.com/rexxars/eventsource-parser)                           | SSE over `fetch` (Bearer auth, POST body)     |
| <img src="https://cdn.simpleicons.org/mockserviceworker/FF6A33" width="18"> | [MSW 3](https://mswjs.io/)                                                              | Mock API for development and tests            |
| <img src="https://cdn.simpleicons.org/vitest/6E9F18" width="18">      | [Vitest](https://vitest.dev/) + [Testing Library](https://testing-library.com/)               | Unit and integration tests                    |
|                                                                       | [Playwright](https://playwright.dev/) + [axe-core](https://github.com/dequelabs/axe-core)     | End-to-end and accessibility tests            |

## Getting started

### Prerequisites

| Tool                                                                                                      | Needed for            |
| --------------------------------------------------------------------------------------------------------- | --------------------- |
| [Node.js 24+](https://nodejs.org/) and [pnpm 12](https://pnpm.io/)                                        | Client                |
| [uv](https://docs.astral.sh/uv/) and [Docker](https://www.docker.com/)                                    | API                   |
| [minikube](https://minikube.sigs.k8s.io/) and [Tilt](https://tilt.dev/)                                   | Full stack on Kubernetes |

```bash
git clone https://github.com/iandresfv/docchat.git
cd docchat
make install
```

### The client alone, against a mock API

The whole API contract is served from [MSW](https://mswjs.io/) in the browser;
no services are needed.

```bash
cd client
pnpm dev:mock       # http://localhost:5173
```

Sign in with **`demo@docchat.dev`** / **`docchat-demo`**. Data lives in the
browser's `localStorage`; clear site data to reset it.

| Try                                                     | To see                          |
| ------------------------------------------------------- | ------------------------------- |
| Upload a PDF whose name contains `scan`                 | A failed ingestion              |
| Send a message containing `/ratelimit` or `/budget`     | Rate limiting with a countdown  |
| Send a message containing `/midstream`                  | A stream that fails halfway     |
| Press `?`                                               | Keyboard shortcuts              |

### The full stack on minikube

Copy `api/.env.example` to `api/.env` and fill in the Anthropic and Voyage
keys (vectors live in pgvector, so Pinecone is optional; the Langfuse keys turn
on tracing), then:

```bash
minikube start
make tilt-up        # Tilt UI on http://localhost:10350, API on http://localhost:8000
```

Tilt deploys the API, the ingestion worker, Postgres, Redis and Garage to the
`docchat-dev` namespace, runs the migrations and bucket setup as Jobs, and
reloads both Python processes on every save. `make sample` signs up
`demo@example.com` (password `demo password 123`) and uploads the sample PDF.
Then run the real client against it:

```bash
cd client
cp .env.example .env.local   # VITE_DEV_API_TARGET defaults to http://localhost:8000
pnpm dev
```

`OBSERVABILITY=1 make tilt-up` adds Prometheus (`:9090`) and Grafana
(`http://localhost:3000`) with two dashboards: API & ingestion, and LLM cost &
quality.

Without a cluster, `make compose-up` runs Postgres, Redis and Garage with Docker
Compose on the same ports; then `make migrate-up`, `make run` and `make worker`.

## API

Base path `/api/v1`, bearer auth unless noted. Errors follow
[RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) problem details with a
`requestId`. The OpenAPI document is exported to
[`api/docs/openapi.json`](api/docs/openapi.json).

| Method        | Endpoint                               | Description                                  |
| ------------- | -------------------------------------- | -------------------------------------------- |
| `POST`        | `/auth/signup` · `/auth/signin`        | Create account / sign in (public)            |
| `GET`         | `/auth/providers`                      | The sign-in methods on offer (public)        |
| `GET`         | `/auth/oauth/{provider}/start`         | Sign in with Google or GitHub (a redirect)   |
| `POST`        | `/auth/refresh` · `/auth/signout`      | Rotate the refresh cookie / revoke it        |
| `GET` `DELETE`| `/auth/me`                             | The signed-in user · delete the account      |
| `GET` `POST`  | `/pdfs`                                | List · upload (multipart, async ingestion)   |
| `GET` `DELETE`| `/pdfs/{id}`                           | Detail with presigned download URL · delete  |
| `GET` `POST`  | `/pdfs/{id}/conversations`             | List · create (optionally pinned to arms)    |
| `GET` `PATCH` `DELETE` | `/conversations/{id}`         | Messages · rename · delete                   |
| `POST`        | `/conversations/{id}/messages`         | Ask, get a cited answer                      |
| `POST`        | `/conversations/{id}/messages/stream`  | Same, streamed as Server-Sent Events         |
| `PUT` `DELETE`| `/messages/{id}/score`                 | Thumbs up/down with optional comment         |
| `GET`         | `/experiments/components` · `/summary` | Arm catalog · aggregated ratings             |
| `GET`         | `/usage/me`                            | Tokens, messages and cost today / this month |

A request over a limit gets `429` with `Retry-After`; a question over the
daily token budget or the monthly cap gets `429 budget-exceeded`. `/metrics`
(Prometheus), `/health` and `/ready` live outside `/api` and are not published
by the ingress.

## Quality

```bash
make check          # API: ruff, mypy (strict), pytest with Postgres via testcontainers; client: ESLint, Prettier, tsc, Vitest
make test-external  # API tests against the real Anthropic, Voyage and Pinecone
make k8s-validate   # every Kustomize overlay rendered and checked with kubeconform
```

The client's integration tests render whole routes against the same MSW
handlers the mock mode uses; Playwright with axe runs end to end against a
mock-mode build (`pnpm test:e2e`). CI runs the checks of each app on every pull
request that touches it, and the end-to-end suite nightly.

### Evaluation

[`api/evals/golden/sample.jsonl`](api/evals/golden/sample.jsonl) holds 35
questions over the sample PDF, each with the page that answers it and a
reference answer.

```bash
make eval-retrieval # hit@k, MRR and nDCG@k per retriever arm; fails below the thresholds
make eval-judge     # answers the set; Claude grades faithfulness and relevancy
```

| Retriever arm | k | hit@k | MRR   | nDCG@k |
| ------------- | - | ----- | ----- | ------ |
| `sim_k4`      | 4 | 1.000 | 0.952 | 0.942  |
| `mmr_k4`      | 4 | 0.971 | 0.936 | 0.684  |
| `mmr_k8`      | 8 | 1.000 | 0.950 | 0.916  |

MMR trades ranking for page diversity by design, which nDCG penalises. The
judge, with `haiku-5-5` and `mmr_k4`, scored faithfulness 0.943 and relevancy
0.865 over the 35 answers, for US$0.0185. The low relevancy marks are questions
whose page MMR passed over, so the answer rightly said the excerpts did not say.

## Deployment

A version tag publishes the API image to GHCR for amd64 and arm64, then a
GitHub Release with that version's changelog and the OpenAPI document. The production overlay
adds an ingress with TLS and SSE-friendly timeouts, a horizontal autoscaler, a
disruption budget and pinned image tags; its secrets come from the cluster's
secret store, with an External Secrets example. [`deploy/README.md`](deploy/README.md) covers the first deploy,
rollback and the signals to watch.

The client image is an unprivileged nginx that serves the SPA on port 8080 and
proxies `/api` with buffering disabled for SSE:

```bash
docker build -t docchat-client client/
docker run -p 8080:8080 -e API_UPSTREAM=http://host.docker.internal:8000 docchat-client
```

## Project structure

```
docchat/
├── api/                     FastAPI backend
│   ├── src/docchat/         api · services · rag · ports · adapters · db · worker · observability · evals
│   ├── tests/               unit · integration (testcontainers) · contract
│   ├── evals/golden/        sample PDF and its golden questions
│   └── docs/openapi.json    exported API contract
├── client/                  React SPA
│   ├── src/                 api · features · components · stores · mocks · lib
│   ├── tests/               unit · integration · e2e
│   └── Dockerfile           Node build → unprivileged nginx
├── deploy/                  compose · k8s (base, overlays dev / prod, observability component)
└── .github/workflows/       ci · e2e · images · release
```

## Support

The public instance at [docchat.app](https://docchat.app) is free to use, and its
server and AI models are paid for by its author. If it is useful to you, you can
support it on [Ko-fi](https://ko-fi.com/nachovalladares) or through
[GitHub Sponsors](https://github.com/sponsors/iandresfv).

## License

Released under the [MIT License](LICENSE).
