from collections.abc import Callable

import pytest
from langchain_anthropic import ChatAnthropic
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_voyageai import VoyageAIEmbeddings
from pydantic import SecretStr

from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.core.settings import MissingSetting, Settings
from docchat.rag.components.catalog import arm_ids
from docchat.rag.components.llms import MODELS, build_chat_model
from docchat.rag.components.registry import (
    CONDENSE_MAX_TOKENS,
    RETRIEVERS,
    ComponentRegistry,
    build_embeddings,
)

KEYED = Settings(_env_file=None, anthropic_api_key=SecretStr("k"), voyage_api_key=SecretStr("k"))


def test_builds_voyage_embeddings_with_the_configured_dimensions() -> None:
    embeddings = build_embeddings(KEYED)

    assert isinstance(embeddings, VoyageAIEmbeddings)
    assert (embeddings.model, embeddings.output_dimension) == ("voyage-4-lite", 1024)


def test_every_catalog_arm_has_a_definition() -> None:
    assert set(MODELS) == set(arm_ids("llm"))
    assert set(RETRIEVERS) == set(arm_ids("retriever"))


@pytest.mark.parametrize(
    ("arm", "thinking", "output_config"),
    [
        ("haiku-5-5", {"type": "disabled"}, {"effort": "low"}),
        ("sonnet-5-5", {"type": "between_tools"}, {"effort": "low"}),
        ("haiku-4-5", None, None),  # no effort parameter on Haiku 4.5
    ],
)
def test_each_model_gets_the_options_its_generation_accepts(
    arm: str, thinking: dict[str, str] | None, output_config: dict[str, str] | None
) -> None:
    llm = build_chat_model(KEYED, arm, max_tokens=300)

    assert isinstance(llm, ChatAnthropic)
    assert (llm.model, llm.max_tokens) == (MODELS[arm], 300)
    assert (llm.thinking, llm.output_config, llm.temperature) == (thinking, output_config, None)


@pytest.mark.parametrize(
    ("build", "variable"),
    [
        (build_embeddings, "VOYAGE_API_KEY"),
        (lambda s: build_chat_model(s, "haiku-5-5", max_tokens=10), "ANTHROPIC_API_KEY"),
    ],
)
def test_a_missing_key_names_its_variable(
    build: Callable[[Settings], object], variable: str
) -> None:
    with pytest.raises(MissingSetting, match=variable):
        build(Settings(_env_file=None))


def test_the_registry_builds_each_component_once_and_reuses_it() -> None:
    built: list[tuple[str, int]] = []

    def chat_models(arm: str, max_tokens: int) -> BaseChatModel:
        built.append((arm, max_tokens))
        return FakeListChatModel(responses=["x"])

    registry = ComponentRegistry(
        KEYED,
        index=InMemoryIndex(),
        embeddings=lambda: DeterministicFakeEmbedding(size=4),
        chat_models=chat_models,
    )

    assert registry.llm("haiku-5-5") is registry.llm("haiku-5-5")
    assert registry.condenser("haiku-5-5") is not registry.llm("haiku-5-5")
    assert built == [("haiku-5-5", 1024), ("haiku-5-5", CONDENSE_MAX_TOKENS)]
    assert registry.retriever("mmr_k8") is registry.retriever("mmr_k8")
    assert (registry.retriever("mmr_k8").k, registry.retriever("mmr_k8").fetch_k) == (8, 24)
    assert registry.retriever("sim_k4").fetch_k is None
