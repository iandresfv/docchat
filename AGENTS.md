# Contributing conventions

Engineering context for anyone working in this repository. Read this before the first change.

## What this is

A RAG application over PDFs: upload a document, ask questions about it, get answers with page
citations, and measure which retrieval and memory configuration actually performs best.

Two applications in one repository: `client/`, a React SPA, and `api/`, a FastAPI backend with
a Celery ingestion worker.

## Ground rules

1. **`make check` is the contract.** Nothing is considered done until it passes. It runs the
   linter, the type checker and the tests for the application you touched. A change that cannot
   be verified by a command is not finished.
2. **Ports keep vendors out of services.** `VectorIndex`, `ObjectStorage`, `TaskQueue` and
   `PdfExtractor` exist so that no service module imports a vendor SDK. If you need a vendor
   call in a service, you need an adapter instead.
3. **`rag/` imports neither HTTP nor SQL.** The graph is driven from the API, from the CLI and
   from the evaluation runner, so it may not depend on any of them.
4. **No deprecated APIs.** This codebase targets LangChain 1.x and LangGraph 1.x. Legacy chains,
   `langchain-community` and `RunnableWithMessageHistory` are out.

## Layout

```
api/            FastAPI backend
  src/docchat/
    api/        routers, dependencies, schemas   — HTTP only
    services/   use cases                        — no vendor SDKs, no FastAPI
    rag/        graph, chunking, retrieval, mmr  — no HTTP, no SQL
    ports/      protocols (4)
    adapters/   one implementation per port
    db/         SQLAlchemy models and repositories
    core/       settings, errors, logging, pricing, rate limiting
    worker/     Celery app and the ingestion task
    observability/  Langfuse tracer, Prometheus metrics
    evals/      retrieval metrics and the LLM judge
  evals/golden/ golden set and its PDF
  tests/        unit / integration / contract
client/         React SPA (feature modules + a thin api/ layer)
deploy/k8s/     kustomize base and overlays
```

## Conventions

- **Python** — 3.13, `uv` for dependencies, ruff for lint and format, mypy in strict mode.
  Everything in the request path is `async`; synchronous SDK calls go to the worker or through
  `run_in_threadpool`.
- **TypeScript** — strict mode. The API types in `client/src/api/types.ts` follow
  `api/docs/openapi.json`; change both in the same pull request.
- **UI text** — lives in `client/src/i18n/messages/`: `en.tsx` is the source and `es.tsx` must
  match its type, so every change of wording touches both languages. Components read it with
  `useT()`; functions outside React take the dictionary or the locale as a parameter. Two unit
  tests guard it: `no-literal-copy` fails on text written in a component, and `dictionaries`
  fails on a Spanish entry left in English.
- **Errors** — a problem the user reads carries a `code` (`ErrorCode` in `core/errors.py`) and
  the numbers of its message in `params`; the client words it from the code. `detail` stays
  English, for the CLI and the logs.
- **Commits** — [Conventional Commits](https://www.conventionalcommits.org). One pull request
  per logical change, squash-merged, at most ~400 changed lines.
- **CHANGELOG** — every pull request adds its own bullet under `[Unreleased]`, in user-facing
  prose, or carries the `skip-changelog` label. CI enforces this.
- **Pull requests** — the description states what changed, why, and how to verify it. The template has the fields.

## Pull requests and `main`

`main` changes only through pull requests, and each one lands as a single commit:

1. Branch from an up-to-date `main`, named after the change (`feat/problem-json-health`).
2. Open the pull request with a Conventional Commit title; it becomes the commit subject.
3. CI must pass. The required checks are `changes` (the path filter), `api`, `client` and
   `changelog`. `api` and `client` run only when their paths change, and a skipped job counts
   as passed. `kustomize` validates the manifests whenever `deploy/` changes; it is not
   required, so read its result before merging.
4. Squash-merge and delete the branch, so `main` keeps one commit per pull request.

Branch protection on `main` enforces this: a pull request is required, the four checks above
are required, history must be linear, and force-pushes and deletion are blocked.

Releases: a `chore(release): prepare vX.Y.Z` pull request renames
`[Unreleased]` to a dated section and bumps the version in `api/pyproject.toml` and
`client/package.json`; once it merges, an annotated `vX.Y.Z` tag is pushed from `main`. The tag
publishes the API image to GHCR (`images.yml`) and then the GitHub Release (`release.yml`).

## Commands

| Command | What it does |
|---|---|
| `make help` | List every target |
| `make check` | Lint, type-check and test everything (**the gate**) |
| `make test-external` | Run the tests marked `external` against the real services, with the keys in `api/.env`; `make check` skips them |
| `make install` | Install dependencies for both applications |
| `make run` | Run the API locally with reload |
| `make worker` | Run the ingestion worker locally; it needs Redis at `CELERY_BROKER_URL` |
| `make openapi` | Export `api/docs/openapi.json`, the API contract; a contract test fails until it is current |
| `make migrate-up` | Apply the database migrations (`docchat migrate`); `make migrate-new m="…"` writes one from model changes |
| `make compose-up` | Run Postgres, Redis and Garage with Docker Compose, for working without a cluster |
| `make secrets-dev` | Copy the API keys from `api/.env` into the dev cluster's Secret |
| `make tilt-up` | Bring the full stack up on minikube |
| `make sample` | Sign up `demo@example.com` and upload the sample PDF through the API |
| `make eval-retrieval` | Score the retriever arms against the golden set (Voyage only); fails below the thresholds |
| `make eval-judge` | Answer the golden set and grade it with Claude; traced in Langfuse when enabled |
| `make k8s-validate` | Render every Kustomize overlay and validate it with kubeconform |

## Things that look like bugs and are not

- **Chat generation does not go through Celery.** Only ingestion is queued: queueing a token
  stream would add latency and failure modes for no gain.
- **The default vector store is pgvector, not Pinecone.** The Pinecone adapter exists and is
  tested, but CI and the demo must work without network.
- **There is no tracing or LLM port.** `BaseChatModel` and the Langfuse callback handler
  already are those seams; wrapping them in an interface would hide streaming and usage
  metadata. `observability.langfuse.Tracer` is a concrete helper, not a port.
- **Rate limiting fails open.** If Redis is unreachable the request proceeds and the event is
  logged. Availability beats enforcement for this workload.
