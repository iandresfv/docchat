"""`docchat` on the command line: ingestion and questions without the HTTP API.

The CLI is a composition root, like `main.py` for the API: it reads the settings, has
`docchat.wiring` build the adapters and hands them to a service. Anything worth testing lives in
the service.
"""

import asyncio
import random
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, BinaryIO
from uuid import UUID

import structlog
import typer
from alembic import command
from sqlalchemy import select

from docchat.adapters.pdf.pypdf_extractor import PypdfExtractor
from docchat.adapters.queue.inline_queue import InlineQueue
from docchat.core.errors import AppError, NotFound
from docchat.core.logging import configure_logging
from docchat.core.settings import MissingSetting, Settings, get_settings
from docchat.db.models import Conversation, Message, MessageRole, Pdf, PdfStatus, Score
from docchat.db.repositories.pdfs import PdfRepository
from docchat.db.repositories.usage import UsageRepository
from docchat.db.repositories.users import UserRepository
from docchat.db.session import Database
from docchat.evals.corpus import CachedEmbeddings, Corpus, build_corpus, load_golden
from docchat.evals.judge import judge
from docchat.evals.retrieval import evaluate as evaluate_retrieval
from docchat.migrations import alembic_config, head_revision, schema_lag
from docchat.observability.langfuse import Tracer
from docchat.ports.task_queue import TaskQueue
from docchat.rag.components.catalog import AXES
from docchat.rag.components.registry import RETRIEVERS, ComponentRegistry, build_embeddings
from docchat.rag.graph import build_chat_graph
from docchat.rag.state import ChatContext
from docchat.services.pdf_service import PdfService
from docchat.wiring import (
    build_ingestion_service,
    build_registry,
    build_storage,
    build_task_queue,
    build_vector_index,
)

logger = structlog.get_logger("docchat.cli")

POLL_SECONDS = 2.0

app = typer.Typer(help="DocChat from the terminal.", no_args_is_help=True, add_completion=False)


@contextmanager
def errors_as_messages() -> Iterator[None]:
    """Expected failures print one line and exit 1; anything else keeps its traceback."""
    try:
        yield
    except (AppError, MissingSetting) as exc:
        typer.secho(f"error: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from exc


@app.callback()
def main() -> None:
    configure_logging(get_settings())


def wait_until(blocker: Callable[[], str | None], *, timeout: float, waiting_for: str) -> None:
    """Poll `blocker` (what still stands in the way, or None) until it clears; exit 1 with the
    last reason once `timeout` seconds pass."""
    deadline = time.monotonic() + timeout
    while reason := blocker():
        if time.monotonic() >= deadline:
            typer.secho(
                f"error: gave up waiting for {waiting_for}: {reason}",
                err=True,
                fg=typer.colors.RED,
            )
            raise typer.Exit(1)
        logger.info("waiting", waiting_for=waiting_for, reason=reason)
        time.sleep(POLL_SECONDS)


@app.command()
def migrate(
    revision: Annotated[str, typer.Argument(help="Target revision; head is the latest.")] = "head",
    wait: Annotated[
        float, typer.Option(help="Seconds to wait for the database to accept connections.")
    ] = 0,
) -> None:
    """Bring the database schema up to REVISION. Applying it twice changes nothing."""
    url = get_settings().database_url
    wait_until(lambda: schema_lag(url, expected=None), timeout=wait, waiting_for="the database")
    command.upgrade(alembic_config(url), revision)


@app.command("wait-for-schema")
def wait_for_schema(
    timeout: Annotated[float, typer.Option(help="Seconds to wait before failing.")] = 300,
) -> None:
    """Wait until the database is at the revision this code expects.

    Run before the API and the worker start (an initContainer), so they never query a schema
    older than their code.
    """
    url = get_settings().database_url
    expected = head_revision()
    wait_until(
        lambda: schema_lag(url, expected=expected),
        timeout=timeout,
        waiting_for=f"schema revision {expected}",
    )
    typer.echo(f"schema at {expected}")


@app.command()
def ingest(
    path: Annotated[
        Path, typer.Argument(exists=True, dir_okay=False, readable=True, help="The PDF file.")
    ],
    email: Annotated[str, typer.Option(help="The account that will own the PDF.")],
    inline: Annotated[
        bool, typer.Option(help="Index it here and wait, without the queue and the worker.")
    ] = False,
) -> None:
    """Upload a PDF for an account, exactly as the API does, and queue its ingestion."""
    settings = get_settings()
    with errors_as_messages(), path.open("rb") as file:
        pdf = asyncio.run(
            _upload(
                settings, file, name=path.name, size=path.stat().st_size, email=email, inline=inline
            )
        )
    typer.echo(f"pdf_id  {pdf.id}\nstatus  {pdf.status}")
    if pdf.status == PdfStatus.READY:
        typer.echo(f"pages   {pdf.page_count}\nchunks  {pdf.chunk_count}")
    elif pdf.status == PdfStatus.FAILED:
        typer.echo(f"error   {pdf.error}")
    else:
        typer.echo("queued: the worker log shows the progress")


async def _upload(
    settings: Settings, file: BinaryIO, *, name: str, size: int, email: str, inline: bool
) -> Pdf:
    database = Database(settings.database_url)
    try:
        async with database.session() as session:
            user = await UserRepository(session).by_email(email)
            if user is None:
                raise NotFound(f"No account for {email}: sign up first.")
            if inline:
                ingestion = build_ingestion_service(settings)
                queue: TaskQueue = InlineQueue(ingestion.ingest, ingestion.fail)
            else:
                queue = build_task_queue(settings)
            service = PdfService(
                session=session,
                pdfs=PdfRepository(session),
                usage=UsageRepository(session),
                storage=build_storage(settings),
                extractor=PypdfExtractor(),
                queue=queue,
                index=build_vector_index(settings),
                settings=settings,
            )
            listing = await service.upload(user.id, filename=name, file=file, size=size)
            await session.refresh(listing.pdf)  # an inline ingestion has moved it along
            return listing.pdf
    finally:
        await database.dispose()


@app.command()
def reingest(
    pdf_id: Annotated[UUID, typer.Argument(help="The PDF to index again.")],
    inline: Annotated[
        bool, typer.Option(help="Index it here and wait, without the queue and the worker.")
    ] = False,
) -> None:
    """Queue an uploaded PDF's ingestion again: after a failure, or to rebuild its vectors."""
    settings = get_settings()
    with errors_as_messages():
        if inline:
            result = build_ingestion_service(settings).ingest(pdf_id)
            if result is None:
                raise NotFound(f"PDF {pdf_id} does not exist.")
            typer.echo(f"pages   {result.page_count}\nchunks  {result.chunk_count}")
            return
        task_id = build_task_queue(settings).enqueue_ingestion(pdf_id)
    typer.echo(f"task    {task_id}\nqueued: the worker log shows the progress")


@app.command()
def ask(
    pdf_id: Annotated[UUID, typer.Argument(help="The id `docchat ingest` printed.")],
    question: Annotated[str, typer.Argument(help="The question, in quotes.")],
    llm: Annotated[str, typer.Option(help="LLM arm.")] = "haiku-5-5",
    retriever: Annotated[str, typer.Option(help="Retriever arm.")] = "sim_k4",
) -> None:
    """Answer a question about an ingested PDF with the chat graph, without a conversation."""
    settings = get_settings()
    with errors_as_messages():
        registry = build_registry(settings, build_vector_index(settings))
        context = ChatContext(
            pdf_id=pdf_id,
            model=registry.model_name(llm),
            llm=registry.llm(llm),
            condenser=registry.condenser(llm),
            retriever=registry.retriever(retriever),
        )
        state = asyncio.run(
            build_chat_graph().ainvoke({"question": question, "history": []}, context=context)
        )
    typer.echo(f"{state['answer']}\n\nSources:")
    for source in state["sources"]:
        preview = " ".join(source.chunk.text.split())
        preview = preview if len(preview) <= 72 else preview[:71] + "…"
        typer.echo(f"  p.{source.chunk.page}  {source.score:.2f}  {preview}")
    usage = state["usage"]
    typer.echo(
        f"\n{usage.model}: {usage.input_tokens} in, {usage.output_tokens} out, "
        f"US${usage.cost_usd:.6f}"
    )


seed_app = typer.Typer(help="Demo data.", no_args_is_help=True)
app.add_typer(seed_app, name="seed")

# Synthetic chance of a thumbs up per arm: different enough for the dashboard, and for the
# selection policy, to show a winner on each axis.
SEED_QUALITY: dict[str, float] = {
    "haiku-5-5": 0.70,
    "haiku-4-5": 0.60,
    "sonnet-5-5": 0.75,
    "sim_k4": 0.55,
    "mmr_k4": 0.65,
    "mmr_k8": 0.72,
    "buffer": 0.66,
    "window_6": 0.58,
    "summary": 0.62,
}


@seed_app.command("experiments")
def seed_experiments(
    email: Annotated[str, typer.Option(help="The account; it needs a ready PDF.")],
    conversations: Annotated[int, typer.Option(min=1, help="Conversations to create.")] = 60,
    answers: Annotated[int, typer.Option(min=1, help="Rated answers per conversation.")] = 3,
    seed: Annotated[int, typer.Option(help="Random seed, for repeatable data.")] = 7,
) -> None:
    """Create conversations with random arms and synthetic rated answers, so the experiment
    summary and the selection policy have data. The answers say they are synthetic."""
    settings = get_settings()
    with errors_as_messages():
        scores = asyncio.run(
            _seed_experiments(settings, email, conversations, answers, random.Random(seed))
        )
    typer.echo(f"seeded {conversations} conversations, {scores} rated answers")


async def _seed_experiments(
    settings: Settings, email: str, conversations: int, answers: int, rng: random.Random
) -> int:
    database = Database(settings.database_url)
    try:
        async with database.session() as session:
            user = await UserRepository(session).by_email(email)
            if user is None:
                raise NotFound(f"No account for {email}: sign up first.")
            pdf = await session.scalar(
                select(Pdf)
                .where(Pdf.user_id == user.id, Pdf.status == PdfStatus.READY)
                .order_by(Pdf.created_at.desc())
            )
            if pdf is None:
                raise NotFound(f"{email} has no ready PDF: upload one first.")
            rated = 0
            for number in range(1, conversations + 1):
                arms = {axis: rng.choice(getattr(settings, f"{axis}_arms")) for axis in AXES}
                conversation = Conversation(
                    pdf_id=pdf.id, user_id=user.id, title=f"Seeded {number}", **arms
                )
                session.add(conversation)
                await session.flush()
                chance = sum(SEED_QUALITY[arm] for arm in arms.values()) / len(arms)
                for turn in range(answers):
                    session.add(
                        Message(
                            conversation_id=conversation.id,
                            seq=2 * turn + 1,
                            role=MessageRole.HUMAN,
                            content="Synthetic question (docchat seed experiments).",
                        )
                    )
                    answer = Message(
                        conversation_id=conversation.id,
                        seq=2 * turn + 2,
                        role=MessageRole.ASSISTANT,
                        content="Synthetic answer (docchat seed experiments).",
                    )
                    session.add(answer)
                    await session.flush()
                    session.add(
                        Score(
                            message_id=answer.id,
                            conversation_id=conversation.id,
                            user_id=user.id,
                            value=1 if rng.random() < chance else -1,
                        )
                    )
                    rated += 1
            await session.commit()
            return rated
    finally:
        await database.dispose()


eval_app = typer.Typer(help="Quality against the golden set (evals/golden).", no_args_is_help=True)
app.add_typer(eval_app, name="eval")

GOLDEN = Path("evals/golden/sample.jsonl")
GOLDEN_PDF = Path("evals/golden/sample.pdf")
GoldenOption = Annotated[Path, typer.Option(exists=True, help="Questions, one JSON per line.")]
PdfOption = Annotated[Path, typer.Option(exists=True, help="The PDF the questions ask about.")]


def _eval_corpus(
    settings: Settings, pdf: Path, questions: list[str]
) -> tuple[Corpus, ComponentRegistry]:
    embeddings = CachedEmbeddings(build_embeddings(settings))
    corpus = build_corpus(pdf, settings, embeddings)
    embeddings.warm(questions)
    registry = ComponentRegistry(settings, index=corpus.index, embeddings=lambda: embeddings)
    return corpus, registry


@eval_app.command("retrieval")
def eval_retrieval(
    golden: GoldenOption = GOLDEN,
    pdf: PdfOption = GOLDEN_PDF,
    min_hit_rate: Annotated[float, typer.Option(help="Fail below this hit@k.")] = 0.9,
    min_mrr: Annotated[float, typer.Option(help="Fail below this MRR.")] = 0.8,
    # MMR trades ranking for page diversity by design, which nDCG penalises.
    min_ndcg: Annotated[float, typer.Option(help="Fail below this nDCG@k.")] = 0.6,
) -> None:
    """hit@k, MRR and nDCG@k of every retriever arm; exits 1 when an arm is below a threshold.
    Calls only the embeddings API."""
    settings = get_settings()
    with errors_as_messages():
        items = load_golden(golden)
        corpus, registry = _eval_corpus(settings, pdf, [item.question for item in items])
        results = evaluate_retrieval(list(RETRIEVERS), registry.retriever, corpus, items)
    typer.echo(f"{len(items)} questions, {len(corpus.chunk_pages)} chunks\n")
    typer.echo(f"{'arm':<10}{'k':>3}{'hit@k':>8}{'MRR':>8}{'nDCG@k':>8}  misses")
    failed = False
    for r in results:
        below = r.hit_rate < min_hit_rate or r.mrr < min_mrr or r.ndcg < min_ndcg
        failed |= below
        typer.secho(
            f"{r.arm:<10}{r.k:>3}{r.hit_rate:>8.3f}{r.mrr:>8.3f}{r.ndcg:>8.3f}  "
            f"{', '.join(r.misses) or '-'}",
            fg=typer.colors.RED if below else None,
        )
    if failed:
        typer.secho(
            f"\nbelow threshold (hit@k {min_hit_rate}, MRR {min_mrr}, nDCG {min_ndcg})",
            err=True,
            fg=typer.colors.RED,
        )
        raise typer.Exit(1)


@eval_app.command("judge")
def eval_judge(
    golden: GoldenOption = GOLDEN,
    pdf: PdfOption = GOLDEN_PDF,
    llm: Annotated[str, typer.Option(help="LLM arm that answers.")] = "haiku-5-5",
    retriever: Annotated[str, typer.Option(help="Retriever arm.")] = "mmr_k4",
    limit: Annotated[int | None, typer.Option(help="Only the first N questions.")] = None,
    min_faithfulness: Annotated[float, typer.Option(help="Fail below this mean.")] = 0.8,
    min_relevancy: Annotated[float, typer.Option(help="Fail below this mean.")] = 0.8,
) -> None:
    """Answer every golden question and have a model grade the answers; with LANGFUSE_ENABLED,
    each answer is a trace carrying its scores. Calls the Claude and embeddings APIs."""
    settings = get_settings()
    with errors_as_messages():
        items = load_golden(golden)[:limit]
        _, registry = _eval_corpus(settings, pdf, [item.question for item in items])
        tracer = Tracer.from_settings(settings)
        report = asyncio.run(
            judge(
                settings,
                registry,
                build_chat_graph(),
                items,
                llm=llm,
                retriever=retriever,
                tracer=tracer,
            )
        )
        asyncio.run(tracer.aclose())
    for g in report.graded:
        flag = typer.colors.RED if min(g.verdict.faithfulness, g.verdict.relevancy) < 0.5 else None
        typer.secho(
            f"{g.item.id}  faith {g.verdict.faithfulness:.2f}  rel {g.verdict.relevancy:.2f}  "
            f"{g.verdict.reason}",
            fg=flag,
        )
    typer.echo(
        f"\n{report.llm} + {report.retriever}: faithfulness {report.faithfulness:.3f}, "
        f"relevancy {report.relevancy:.3f}, {len(report.graded)} answers, "
        f"US${report.cost_usd:.4f}"
    )
    if report.faithfulness < min_faithfulness or report.relevancy < min_relevancy:
        typer.secho("below threshold", err=True, fg=typer.colors.RED)
        raise typer.Exit(1)
