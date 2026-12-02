"""The upstream failures an answer can hit that are not the request's fault: a model, the
embeddings or the vector index that is busy, rate-limiting or unreachable. Services catch this
tuple and answer 503 without importing any vendor SDK themselves."""

import anthropic
from pinecone.errors import PineconeConnectionError, PineconeTimeoutError, ServiceError
from pinecone.errors import RateLimitError as PineconeRateLimitError
from voyageai import error as voyage

from docchat.core.errors import UpstreamUnavailable

UPSTREAM_ERRORS: tuple[type[Exception], ...] = (
    UpstreamUnavailable,
    anthropic.APIConnectionError,  # includes timeouts
    anthropic.RateLimitError,
    anthropic.InternalServerError,  # 5xx, including 529 overloaded
    voyage.RateLimitError,
    voyage.ServiceUnavailableError,
    voyage.ServerError,
    voyage.APIConnectionError,
    voyage.Timeout,
    PineconeRateLimitError,
    ServiceError,
    PineconeConnectionError,
    PineconeTimeoutError,
)
