# Deploying DocChat

```
deploy/
├── compose/                       Postgres, Redis and Garage for work without a cluster
│   └── prod/                      the whole stack on one server, behind a Cloudflare Tunnel
└── k8s/
    ├── base/                      api, worker, postgres, redis, garage, migrate and bucket Jobs
    ├── components/observability/  optional Prometheus + Grafana with two dashboards
    └── overlays/
        ├── dev/                   minikube via Tilt: namespace docchat-dev, live reload
        ├── dev-observability/     dev plus the observability component
        └── prod/                  namespace docchat, ingress, HPA, PDB, pinned images
```

`make k8s-validate` renders every overlay and checks it with kubeconform.

## Local cluster

```bash
minikube start
make tilt-up                    # or OBSERVABILITY=1 make tilt-up for Prometheus and Grafana
```

`make secrets-dev` (run by Tilt whenever `api/.env` changes) copies the Anthropic, Voyage,
Pinecone and Langfuse variables from `api/.env` into the Secret `docchat-api-keys`. Nothing else
in the dev overlay is secret. `make k8s-delete` removes the namespace and its volumes.

## One server

[`compose/prod/`](compose/prod/README.md) runs the whole stack with Docker Compose on a single
host behind a Cloudflare Tunnel, with no port open, and deploys each release by itself. It is
the cheapest way to run DocChat in public.

## Production on Kubernetes

### Before the first deploy

1. **Image.** Tag a release; CI publishes `ghcr.io/<owner>/docchat-api:<version>`. Set the tag in
   `overlays/prod/kustomization.yaml` (`images:`), never `latest`.
2. **Cluster add-ons.** ingress-nginx, cert-manager with a `ClusterIssuer` named `letsencrypt`,
   metrics-server (for the HPA), and External Secrets Operator or SOPS for secrets.
3. **Secrets.** The overlay reads these Secrets and creates none of them:

   | Secret | Keys |
   |---|---|
   | `docchat-api-keys` | `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY`, `JWT_SECRET` (32+ random bytes), `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `PINECONE_API_KEY` with `VECTOR_STORE=pinecone` |
   | `docchat-database` | `DATABASE_URL` |
   | `docchat-postgres` | `password` |
   | `docchat-s3` | `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` |
   | `docchat-garage` | `rpc-secret`, `admin-token` |

   `overlays/prod/external-secret.example.yaml` shows them as `ExternalSecret`s.
4. **Configuration.** Replace the example hosts in `kustomization.yaml` and `ingress.yaml`
   (`CORS_ALLOWED_ORIGINS`, `PUBLIC_BASE_URL`, `API_PUBLIC_URL`, `S3_PUBLIC_ENDPOINT_URL`, the
   Ingress host) and set `TRUSTED_PROXIES` to the ingress controller's pod CIDR. The API
   refuses to start in production with the development JWT secret, without
   `COOKIE_SECURE=true` or with a public URL that is not `https://`.
5. **Sign-in.** Email and password work out of the box. For Google or GitHub, create an OAuth
   client at the provider with the callback URL
   `<API_PUBLIC_URL>/api/v1/auth/oauth/<google|github>/callback`, and add its
   `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` (or the `GITHUB_` pair) to `docchat-api-keys`.
   A public deployment sets `AUTH_PASSWORD_ENABLED=false`, so that every account has an email
   a provider verified.
6. **Vector store.** pgvector needs nothing: the migrations create the `chunks` table and its
   HNSW index. Pinecone needs an index named `PINECONE_INDEX_NAME` with 1024 dimensions, cosine
   metric, serverless on aws/us-east-1.
7. **Langfuse.** A project in Langfuse Cloud (or a self-hosted one through
   `LANGFUSE_BASE_URL`) and its API keys. Langfuse prices the Claude models itself; the app's own
   cost accounting (`core/pricing.py`) remains the reference.

### Deploy

```bash
kubectl kustomize deploy/k8s/overlays/prod | kubectl apply -f -
kubectl -n docchat rollout status deploy/docchat-api deploy/docchat-worker
```

The `docchat-migrate` Job applies the migrations; the API and worker pods wait for the schema
(`docchat wait-for-schema`) before they start. To run a later migration, delete the finished Job
and apply again.

### Rollback

Set the previous image tag and apply. A migration that is not backwards compatible needs
`docchat migrate <revision>` from a pod of the new image first.

## Operating

| Signal | Where | What it usually means |
|---|---|---|
| `/ready` failing | pod events | a dependency is down; the pod leaves the Service but is not restarted |
| `docchat_budget_rejections_total{scope="monthly_usd"}` | Grafana, LLM cost | the global cap was reached: raise `GLOBAL_MONTHLY_USD_CAP` or wait for the month |
| `docchat_budget_rejections_total{scope="requests"}` high | Grafana, API | a client is hammering the API; check `TRUSTED_PROXIES` if every user shares one IP |
| 503 `upstream-unavailable` | API logs `chat.upstream_failed` | Anthropic, Voyage or Pinecone failed; nothing was stored |
| `docchat_ingestion_total{status="failed"}` | Grafana, ingestion | the PDF's `error` says why; `docchat reingest <pdf_id>` retries it |
| `docchat_sse_active_streams` high and flat | Grafana, API | disconnects are not reaching the API: check the ingress timeouts |
| A bad answer | Langfuse, session = conversation id | the trace shows the condensed question, the retrieved chunks and the prompt |

**Scaling.** The API scales on CPU between 2 and 6 replicas; answers are I/O-bound, so watch
`docchat_ttft_seconds` before raising the limits. Workers scale by replicas; each runs two
ingestions at a time.

**Shutting down.** A terminating pod leaves the Service and keeps serving for 5 s (`preStop`),
then gets SIGTERM. Open answer streams are cut at once (sse-starlette's shutdown grace period
is 0); each saves its partial answer, and the API waits up to 20 s for those saves before it
closes its pools, within the 30 s grace period.
