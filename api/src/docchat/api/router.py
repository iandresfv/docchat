"""Everything under `/api/v1`. Health, readiness and metrics stay at the root, where probes and
scrapers expect them."""

from fastapi import APIRouter

from docchat.api.routes import (
    auth,
    conversations,
    experiments,
    files,
    messages,
    oauth,
    pdfs,
    scores,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(oauth.router)
api_router.include_router(pdfs.router)
api_router.include_router(conversations.router)
api_router.include_router(messages.router)
api_router.include_router(scores.router)
api_router.include_router(experiments.router)
api_router.include_router(files.router)
