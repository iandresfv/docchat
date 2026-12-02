import re
from pathlib import Path
from uuid import UUID

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from typer.testing import CliRunner

from docchat import cli
from docchat.adapters.vector.memory_index import InMemoryIndex
from docchat.core.settings import Settings
from docchat.ports.vector_index import Chunk, VectorIndex
from docchat.rag.components.registry import ComponentRegistry

runner = CliRunner()


@pytest.fixture
def cli_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    settings = Settings(_env_file=None, fs_storage_dir=tmp_path / "storage")
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    return settings


def test_ask_prints_the_answer_its_sources_and_its_cost(
    cli_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    embeddings = DeterministicFakeEmbedding(size=8)
    index = InMemoryIndex()
    pdf_id = UUID("00000000-0000-4000-8000-000000000001")
    text = "Chat generation is not queued."
    index.upsert([Chunk(f"{pdf_id}:0003:0000", pdf_id, 3, 0, text, embeddings.embed_query(text))])
    answer = AIMessage(
        "It is not [p.3].",
        usage_metadata={"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100},
    )

    def scripted(arm: str, max_tokens: int) -> BaseChatModel:
        return GenericFakeChatModel(messages=iter([answer]))

    def registry(settings: Settings, _: VectorIndex) -> ComponentRegistry:
        return ComponentRegistry(
            settings, index=index, embeddings=lambda: embeddings, chat_models=scripted
        )

    monkeypatch.setattr(cli, "build_vector_index", lambda _: index)
    monkeypatch.setattr(cli, "build_registry", registry)

    result = runner.invoke(cli.app, ["ask", str(pdf_id), "Is chat queued?"])

    assert result.exit_code == 0, result.output
    assert "It is not [p.3]." in result.output
    assert re.search(r"p\.3  \d\.\d\d  Chat generation is not queued\.\n", result.output)
    # 1000 tokens at $0.10 plus 100 at $0.50, per million
    assert "claude-haiku-5-5: 1000 in, 100 out, US$0.000150" in result.output
