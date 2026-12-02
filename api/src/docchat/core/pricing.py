"""What a model call costs. Prices in US dollars per million tokens, from Anthropic's pricing
page on `PRICES_AS_OF`; a unit test pins the table, so a price change is a visible diff.

A cache read costs a fraction of an input token; a cache write (5-minute TTL) costs 1.25 of one.
"""

from dataclasses import dataclass
from datetime import date

PRICES_AS_OF = date(2026, 11, 3)


@dataclass(frozen=True, slots=True)
class ModelPrice:
    input: float
    output: float
    cache_read: float
    cache_write: float


PRICES: dict[str, ModelPrice] = {
    # Prompts up to 100K tokens; a PDF's excerpts and a trimmed history stay far below.
    "claude-haiku-5-5": ModelPrice(input=0.10, output=0.50, cache_read=0.01, cache_write=0.125),
    "claude-haiku-4-5": ModelPrice(input=1.00, output=5.00, cache_read=0.10, cache_write=1.25),
    "claude-sonnet-5-5": ModelPrice(input=2.00, output=10.00, cache_read=0.10, cache_write=2.50),
}


def cost_usd(
    model: str,
    *,
    uncached_input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    """Raises `KeyError` for a model without a price: better than reporting a free call."""
    price = PRICES[model]
    total = (
        uncached_input_tokens * price.input
        + output_tokens * price.output
        + cache_read_tokens * price.cache_read
        + cache_write_tokens * price.cache_write
    )
    return round(total / 1_000_000, 8)
