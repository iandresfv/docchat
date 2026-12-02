"""The chat models behind the LLM arms. The only module that names `ChatAnthropic`."""

from typing import Any

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from pydantic import SecretStr

from docchat.core.settings import Settings, require_secret

MODELS: dict[str, str] = {
    "haiku-5-5": "claude-haiku-5-5",
    "haiku-4-5": "claude-haiku-4-5",
    "sonnet-5-5": "claude-sonnet-5-5",
}

# Request options per model generation. Answering from a handful of excerpts needs no extended
# thinking, and turning it off keeps latency and output tokens down. Each generation spells it
# differently, and none of the current ones accepts a non-default temperature.
_OPTIONS: dict[str, dict[str, Any]] = {
    # Thinking may be disabled at effort "high" or below.
    "claude-haiku-5-5": {"thinking": {"type": "disabled"}, "output_config": {"effort": "low"}},
    # "disabled" is a 400 on Sonnet 5.5; "between_tools" is its thinking-off mode.
    "claude-sonnet-5-5": {
        "thinking": {"type": "between_tools"},
        "output_config": {"effort": "low"},
    },
    # Haiku 4.5 thinks only when asked and accepts no `effort`.
    "claude-haiku-4-5": {},
}


def build_chat_model(settings: Settings, arm: str, *, max_tokens: int) -> BaseChatModel:
    model = MODELS[arm]
    return ChatAnthropic(
        model=model,
        max_tokens=max_tokens,
        anthropic_api_key=SecretStr(
            require_secret(settings.anthropic_api_key, "ANTHROPIC_API_KEY")
        ),
        **_OPTIONS[model],
    )
