"""Token usage of one answer, summed over the model calls that produced it."""

from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage

from docchat.core.pricing import cost_usd


@dataclass(frozen=True, slots=True)
class TokenUsage:
    model: str = ""  # empty only in LangGraph's starting value, before the first call
    # All input tokens, cached ones included (LangChain's convention); the two cache counts
    # say how many of them were read from or written to the prompt cache.
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @classmethod
    def of(cls, model: str, message: AIMessage) -> "TokenUsage":
        usage = message.usage_metadata
        if usage is None:
            return cls(model)
        details: dict[str, Any] = dict(usage.get("input_token_details") or {})
        # With a TTL breakdown, langchain-anthropic moves the writes to per-TTL keys and sets
        # `cache_creation` to 0, so all three are added.
        writes = sum(
            details.get(key) or 0
            for key in ("cache_creation", "ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens")
        )
        return cls(
            model=model,
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            cache_read_tokens=details.get("cache_read") or 0,
            cache_write_tokens=writes,
        )

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            model=self.model or other.model,
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
        )

    @property
    def cost_usd(self) -> float:
        return cost_usd(
            self.model,
            uncached_input_tokens=self.input_tokens
            - self.cache_read_tokens
            - self.cache_write_tokens,
            output_tokens=self.output_tokens,
            cache_read_tokens=self.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens,
        )

    def as_dict(self) -> dict[str, Any]:
        """The shape stored in `messages.usage` and returned to the client."""
        return {
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "cost_usd": self.cost_usd,
        }
