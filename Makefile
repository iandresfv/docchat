.DEFAULT_GOAL := help
.PHONY: help tools install run worker lint fmt type test test-external eval-retrieval eval-judge check openapi sample migrate-up migrate-new migrate-down secrets-dev k8s-validate tilt-up tilt-down k8s-dev compose-up compose-down k8s-delete

API := uv run --directory api
# Every cluster command names its context: nothing here may reach a cluster other than minikube.
KUBECTL := kubectl --context minikube
DEV_NAMESPACE := docchat-dev
API_URL ?= http://localhost:8000
DEMO_LOGIN := {"email": "demo@example.com", "password": "demo password 123"}

help: ## List every target
	@awk 'BEGIN {FS = ":.*## "} /^[a-z0-9-]+:.*## / {printf "  %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

tools: ## Verify the required tools are installed
	@for tool in uv pnpm; do \
		command -v $$tool >/dev/null || { echo "missing: $$tool"; exit 1; }; \
	done
	@echo "ok: uv, pnpm"

install: ## Install dependencies for both applications
	uv sync --directory api
	pnpm --dir client install

run: ## Run the API locally with reload
	$(API) uvicorn docchat.main:app --reload

worker: ## Run the ingestion worker locally; needs Redis at CELERY_BROKER_URL
	$(API) celery -A docchat.worker.celery_app worker -Q ingestion --pool threads --concurrency 2

lint: ## Lint and check formatting of the API
	$(API) ruff check .
	$(API) ruff format --check .

fmt: ## Apply lint fixes and formatting to the API
	$(API) ruff check --fix .
	$(API) ruff format .

type: ## Type-check the API
	$(API) mypy

test: ## Test the API
	$(API) pytest

test-external: ## Test the API against the real services, with the keys in api/.env
	$(API) --env-file .env pytest -m external

eval-retrieval: ## Retrieval metrics per retriever arm on the golden set; fails below the thresholds
	$(API) docchat eval retrieval

eval-judge: ## Answer the golden set and grade it with a model (Claude + Voyage; traced in Langfuse)
	$(API) docchat eval judge

check: lint type test ## Lint, type-check and test everything (the gate)
	pnpm --dir client check

openapi: ## Export api/docs/openapi.json, the API contract the client is written against
	$(API) python scripts/export_openapi.py

migrate-up: ## Apply the database migrations to DATABASE_URL (default: the dev cluster's Postgres)
	$(API) docchat migrate

migrate-new: ## Write a migration from the model changes: make migrate-new m="add pdf tags"
	@test -n "$(m)" || { echo 'usage: make migrate-new m="what changed"'; exit 1; }
	$(API) alembic revision --autogenerate -m "$(m)"

migrate-down: ## Revert the latest migration
	$(API) alembic downgrade -1

sample: ## Sign up demo@example.com (once) and upload the sample PDF through the API at API_URL
	@curl -s -o /dev/null -X POST $(API_URL)/api/v1/auth/signup \
		-H 'content-type: application/json' -d '$(DEMO_LOGIN)'
	@token=$$(curl -sf -X POST $(API_URL)/api/v1/auth/signin -H 'content-type: application/json' \
		-d '$(DEMO_LOGIN)' | python3 -c 'import json, sys; print(json.load(sys.stdin)["access_token"])') \
	&& curl -sf -X POST $(API_URL)/api/v1/pdfs -H "Authorization: Bearer $$token" \
		-F 'file=@api/evals/golden/sample.pdf;type=application/pdf' && echo

secrets-dev: ## Copy the API keys from api/.env into the dev cluster's Secret docchat-api-keys
	@test -f api/.env || { echo "missing api/.env: copy api/.env.example and fill in the keys"; exit 1; }
	@$(KUBECTL) create namespace $(DEV_NAMESPACE) --dry-run=client -o yaml | $(KUBECTL) apply -f - >/dev/null
	@grep -E '^((ANTHROPIC|VOYAGE|PINECONE)_API_KEY|LANGFUSE_[A-Z_]+)=.' api/.env \
		| sed -E 's/^([A-Z_]+)=["'\'']?([^"'\'']*)["'\'']?$$/\1=\2/' \
		| $(KUBECTL) -n $(DEV_NAMESPACE) create secret generic docchat-api-keys \
			--from-env-file=/dev/stdin --dry-run=client -o yaml \
		| $(KUBECTL) apply -f -

k8s-validate: ## Render every overlay and validate it against the Kubernetes schemas (kubeconform)
	@for overlay in dev dev-observability prod; do \
		echo "$$overlay:"; \
		kubectl kustomize deploy/k8s/overlays/$$overlay \
			| docker run --rm -i ghcr.io/yannh/kubeconform:v0.7.0 -strict -summary -kubernetes-version 1.33.0 \
			|| exit 1; \
	done

tilt-up: ## Bring the full stack up on minikube with live reload; the Tilt UI is on :10350
	tilt up

tilt-down: ## Remove what tilt-up deployed; Postgres keeps its volume
	tilt down

k8s-dev: secrets-dev ## Build the dev image into minikube and apply the dev overlay, without Tilt
	docker build --target dev -t docchat-api:latest api
	minikube image load docchat-api:latest
	@# A Job cannot be changed once created; deleting the Jobs makes apply run them again.
	$(KUBECTL) -n $(DEV_NAMESPACE) delete job docchat-migrate docchat-garage-bootstrap --ignore-not-found
	$(KUBECTL) apply -k deploy/k8s/overlays/dev
	$(KUBECTL) -n $(DEV_NAMESPACE) rollout restart deploy/docchat-api deploy/docchat-worker

compose-up: ## Run Postgres, Redis and Garage with Docker Compose, for working without a cluster
	docker compose -f deploy/compose/docker-compose.yml up -d --wait postgres redis garage
	docker compose -f deploy/compose/docker-compose.yml run --rm garage-bootstrap

compose-down: ## Stop the Compose services; their volumes stay
	docker compose -f deploy/compose/docker-compose.yml down

k8s-delete: ## Delete the dev namespace and everything in it, volumes included
	$(KUBECTL) delete namespace $(DEV_NAMESPACE) --ignore-not-found
	@# minikube's volume provisioner keeps a deleted volume's directory, and a new volume with the
	@# same name would find the old data (and the old Postgres password) in it.
	minikube ssh -- sudo rm -rf /tmp/hostpath-provisioner/$(DEV_NAMESPACE)
