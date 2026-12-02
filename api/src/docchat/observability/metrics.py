"""Prometheus metrics, defined once per process.

The API serves them at /metrics next to the HTTP metrics of the instrumentator; the worker, on
its own port (`WORKER_METRICS_PORT`). Labels are bounded sets (models, arms, statuses), never
ids, so the series count stays small.
"""

from prometheus_client import Counter, Gauge, Histogram

from docchat.rag.usage import TokenUsage

# Seconds; LLM calls take from a fraction of a second to tens of seconds.
LLM_BUCKETS = (0.25, 0.5, 1, 2, 4, 8, 16, 32, 64)

LLM_TOKENS_TOTAL = Counter(
    "docchat_llm_tokens_total",
    "Tokens billed by the model provider, by model and kind.",
    ["model", "kind"],  # kind: input, output, cache_read, cache_write
)
LLM_COST_USD_TOTAL = Counter(
    "docchat_llm_cost_usd_total",
    "What the answers cost, in USD, from core/pricing.py.",
    ["model"],
)
LLM_LATENCY_SECONDS = Histogram(
    "docchat_llm_latency_seconds",
    "One model call, by model and graph step.",
    ["model", "phase"],  # phase: condense, generate, summarize
    buckets=LLM_BUCKETS,
)
TTFT_SECONDS = Histogram(
    "docchat_ttft_seconds",
    "Time from the question to the first streamed token of its answer.",
    buckets=LLM_BUCKETS,
)
RETRIEVAL_SECONDS = Histogram(
    "docchat_retrieval_seconds",
    "Embedding the query and searching the vector store.",
    ["backend"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 4),
)
INGESTION_SECONDS = Histogram(
    "docchat_ingestion_seconds",
    "One PDF from download to indexed chunks.",
    buckets=(1, 2, 5, 10, 30, 60, 120, 300),
)
INGESTION_TOTAL = Counter(
    "docchat_ingestion_total",
    "Ingestion attempts by outcome.",
    ["status"],  # ready, failed
)
SCORES_TOTAL = Counter(
    "docchat_scores_total",
    "Thumbs given to answers, by the answer's arms and the thumb.",
    ["llm", "retriever", "memory", "value"],
)
BUDGET_REJECTIONS_TOTAL = Counter(
    "docchat_budget_rejections_total",
    "Requests refused by a limit, by which one.",
    ["scope"],  # requests, messages, conversation, daily_tokens, monthly_usd
)
SSE_ACTIVE_STREAMS = Gauge(
    "docchat_sse_active_streams",
    "Answers being streamed right now. High and flat means disconnects go undetected.",
)


def record_usage(usage: TokenUsage) -> None:
    if not usage.model:
        return
    for kind, tokens in (
        ("input", usage.input_tokens),
        ("output", usage.output_tokens),
        ("cache_read", usage.cache_read_tokens),
        ("cache_write", usage.cache_write_tokens),
    ):
        if tokens:
            LLM_TOKENS_TOTAL.labels(usage.model, kind).inc(tokens)
    LLM_COST_USD_TOTAL.labels(usage.model).inc(usage.cost_usd)
