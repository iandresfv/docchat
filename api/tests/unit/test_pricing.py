from datetime import date

import pytest
from langchain_core.messages import AIMessage

from docchat.core.pricing import PRICES, PRICES_AS_OF, ModelPrice, cost_usd
from docchat.rag.usage import TokenUsage


def test_the_price_table_is_the_dated_snapshot() -> None:
    # Changing a price must change this test: the cost every answer reports depends on it.
    assert date(2026, 11, 3) == PRICES_AS_OF
    assert {
        "claude-haiku-5-5": ModelPrice(0.10, 0.50, 0.01, 0.125),
        "claude-haiku-4-5": ModelPrice(1.00, 5.00, 0.10, 1.25),
        "claude-sonnet-5-5": ModelPrice(2.00, 10.00, 0.10, 2.50),
    } == PRICES


def test_cost_adds_each_kind_of_token_at_its_price() -> None:
    cost = cost_usd(
        "claude-haiku-5-5",
        uncached_input_tokens=1_000_000,
        output_tokens=1_000_000,
        cache_read_tokens=1_000_000,
        cache_write_tokens=1_000_000,
    )

    assert cost == pytest.approx(0.10 + 0.50 + 0.01 + 0.125)


def test_a_model_without_a_price_is_an_error_not_free() -> None:
    with pytest.raises(KeyError):
        cost_usd("claude-unknown", uncached_input_tokens=1, output_tokens=1)


def test_usage_reads_langchain_metadata_and_prices_cached_tokens_apart() -> None:
    reply = AIMessage(
        "answer",
        usage_metadata={
            "input_tokens": 3000,  # 2000 read from cache + 400 written + 600 uncached
            "output_tokens": 200,
            "total_tokens": 3200,
            "input_token_details": {
                "cache_read": 2000,
                "cache_creation": 0,
                "ephemeral_5m_input_tokens": 400,
            },
        },
    )

    usage = TokenUsage.of("claude-haiku-5-5", reply)

    assert (usage.cache_read_tokens, usage.cache_write_tokens) == (2000, 400)
    expected = (600 * 0.10 + 200 * 0.50 + 2000 * 0.01 + 400 * 0.125) / 1_000_000
    assert usage.cost_usd == pytest.approx(expected)


def test_usages_add_up_and_keep_the_model() -> None:
    first = TokenUsage("claude-haiku-5-5", input_tokens=10, output_tokens=2)
    total = TokenUsage() + first + TokenUsage("claude-haiku-5-5", input_tokens=5, output_tokens=1)

    assert (total.model, total.input_tokens, total.output_tokens) == ("claude-haiku-5-5", 15, 3)
    assert total.as_dict()["cost_usd"] == total.cost_usd
