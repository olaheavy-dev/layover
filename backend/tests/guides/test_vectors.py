"""Tests for searching guides by meaning (app.guides.vectors), issue #437.

Expected failure before the module exists: `app.guides.vectors` cannot be imported.
"""

from __future__ import annotations

import asyncio
import gc
import re
import subprocess
import sys
import threading
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
import structlog
from sqlalchemy import event, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.contract.widgets.passages import Passages
from app.guides import vectors as module
from app.guides.models import EMBEDDING, Guide, GuidePassageRow
from app.guides.search import search_guides
from app.guides.store import ensure_guide
from app.guides.vectors import (
    BATCH,
    DIMENSIONS,
    Embedder,
    FastEmbedder,
    GuideVectors,
    guide_vectors,
    join_ranks,
)
from app.settings import Settings
from tests.facts.places import LISBON, ROME
from tests.guides.wiki import Page, Wiki

Sessions = async_sessionmaker[AsyncSession]
LISBON_PAGE = Page(
    "Lisbon",
    "Lisbon sits on hills.\n\n==Eat==\nGrilled sardines are the local dish.\n\n"
    "Bakeries sell custard tarts.\n\n==Get around==\nTrams climb the hills.\n\n"
    "==Drink==\nThe night streets are safe and full of bars.",
    revid=5463699,
    timestamp="2026-11-02T23:30:00Z",
)
ROME_PAGE = Page("Rome", "==Eat==\nRoman pastry is sweet.", revid=7)
# Words that share no word with the passage they mean, so text search cannot find it.
BY_MEANING = "Any sweet treat?"
TARTS = "Bakeries sell custard tarts."

# The fake model: one direction for each meaning. A text with none of the words points its own way
# (a passage) or another (a question), so the two are never alike.
MEANINGS = (("tart", "sweet", "pastry"), ("bars", "nightlife"), ("sardine", "fish"), ("tram",))


def direction(*at: int) -> list[float]:
    return [1.0 if i in at else 0.0 for i in range(DIMENSIONS)]


def meaning(text: str, otherwise: int) -> list[float]:
    found = [i for i, words in enumerate(MEANINGS) if any(w in text.lower() for w in words)]
    return direction(*found) if found else direction(otherwise)


class Fake:
    """An `Embedder` that records its calls. `hold`, when set, blocks the calls of that kind."""

    def __init__(self) -> None:
        self.batches: list[list[str]] = []
        self.questions: list[str] = []
        self.threads: set[str] = set()
        self.hold_passages: threading.Event | None = None
        self.hold_question: threading.Event | None = None
        self.fails: Exception | None = None
        self.running = 0
        self.most_running = 0
        self.order: list[str] = []  # each call as it starts
        self.entered = threading.Event()  # a call has started

    def _enter(self, hold: threading.Event | None) -> None:
        self.threads.add(threading.current_thread().name)
        self.running += 1
        self.most_running = max(self.most_running, self.running)
        self.entered.set()
        try:
            if hold is not None:
                assert hold.wait(5)
            if self.fails is not None:
                raise self.fails
        finally:
            self.running -= 1

    def passages(self, texts: Sequence[str]) -> list[list[float]]:
        self.batches.append(list(texts))
        self.order.append("batch")
        self._enter(self.hold_passages)
        return [meaning(text, 100) for text in texts]

    def question(self, text: str) -> list[float]:
        self.questions.append(text)
        self.order.append("question")
        self._enter(self.hold_question)
        return meaning(text, 200)


Make = Callable[..., GuideVectors]


@pytest.fixture
async def make() -> AsyncIterator[Make]:
    made: list[GuideVectors] = []

    def build(embedder: Embedder, **options: Any) -> GuideVectors:
        made.append(GuideVectors(lambda: embedder, **options))
        return made[-1]

    yield build
    for vectors in made:
        await vectors.close()


async def store(sessions: Sessions) -> None:
    wiki = Wiki({"Q597": LISBON_PAGE, "Q220": ROME_PAGE})
    async with wiki.client() as client:
        for place in (LISBON, ROME):
            await ensure_guide(place, client=client, sessions=sessions)


async def ask(
    sessions: Sessions, question: str, vectors: GuideVectors | None, place: Any = LISBON
) -> Passages:
    async with Wiki().client() as client:  # nothing to fetch: the guide is stored
        return await search_guides(
            place, question, client=client, sessions=sessions, vectors=vectors
        )


def texts(card: Passages) -> list[str]:
    return [p.text for p in card.passages]


async def filled(sessions: Sessions, vectors: GuideVectors, place: str = "Q597") -> None:
    vectors.fill_later(place, sessions)
    await vectors.settle()


async def embeddings(sessions: Sessions, place: str = "Q597") -> list[Any]:
    query = (
        select(EMBEDDING)
        .where(GuidePassageRow.place_id == place)
        .order_by(GuidePassageRow.position)
    )
    async with sessions() as session:
        return list(await session.scalars(query))


def test_join_ranks_orders_by_the_sum_of_one_over_k_plus_rank() -> None:
    """Working: score(p) = sum over the lists holding p of 1 / (60 + its rank from 1). Lists
    [1, 2, 3] and [3, 4, 1]: 1 and 3 each get 1/61 + 1/63 = 0.032266; 2 and 4 each get
    1/62 = 0.016129. Equal scores keep the order first seen, the first list first: 1, 3, 2, 4.
    Source: reciprocal rank fusion, Cormack, Clarke and Buettcher, SIGIR 2009, with its k = 60
    (https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf).
    """
    assert join_ranks([[1, 2, 3], [3, 4, 1]]) == [1, 3, 2, 4]


def test_join_ranks_puts_a_passage_in_both_lists_above_a_first_place_in_one() -> None:
    """Working: lists [5, 6] and [7, 6]: 6 gets 1/62 + 1/62 = 0.032258; 5 and 7 each get
    1/61 = 0.016393. So 6, then 5 (first list), then 7.
    Source: the same formula (Cormack, Clarke and Buettcher, SIGIR 2009).
    """
    assert join_ranks([[5, 6], [7, 6]]) == [6, 5, 7]


def test_join_ranks_uses_k_to_weigh_the_first_places() -> None:
    """Working: lists [1, 8, 9, 2] and [3, 8, 9, 2]. With k = 0, 1 gets 1/1 = 1 and 2 gets
    1/4 + 1/4 = 0.5, so 1 comes first; with k = 60, 1 gets 1/61 = 0.016393 and 2 gets
    2/64 = 0.03125, so 2 comes first.
    Source: the same formula (Cormack, Clarke and Buettcher, SIGIR 2009).
    """
    lists = [[1, 8, 9, 2], [3, 8, 9, 2]]
    at_zero = join_ranks(lists, k=0)
    assert at_zero.index(1) < at_zero.index(2)
    assert join_ranks(lists).index(2) < join_ranks(lists).index(1)


def test_join_ranks_counts_a_passage_once_in_each_list() -> None:
    """Working: in [[1, 1, 1], [2], [2]], 1 is in one list (1/61) and 2 in two (2/61).
    Source: the same formula (Cormack, Clarke and Buettcher, SIGIR 2009).
    """
    assert join_ranks([[1, 1, 1], [2], [2]]) == [2, 1]


def test_join_ranks_of_nothing_is_nothing() -> None:
    assert join_ranks([]) == []
    assert join_ranks([[], []]) == []


def test_the_switch_is_off_unless_set() -> None:
    settings = Settings(_env_file=None)
    assert settings.guide_vectors is False
    assert guide_vectors(settings) is None


def test_with_the_switch_off_fastembed_is_never_imported() -> None:
    """A fresh interpreter, because another test may already have imported the package."""
    code = (
        "import sys\n"
        "import app.main, app.guides.search\n"
        "from app.guides.vectors import guide_vectors\n"
        "from app.settings import Settings\n"
        "assert guide_vectors(Settings(_env_file=None)) is None\n"
        "assert not {'fastembed', 'onnxruntime'} & set(sys.modules)\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True, env={"ENV_FILE": ""})  # noqa: S603


@pytest.mark.anyio
async def test_with_the_switch_off_search_answers_and_never_reads_the_vector_column(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, "fastembed", None)  # any import of it now fails
    statements: list[str] = []

    def note(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        statements.append(statement)

    engine = sessions.kw["bind"].sync_engine
    event.listen(engine, "before_cursor_execute", note)
    try:
        await store(sessions)
        card = await ask(sessions, "custard tarts", None)
    finally:
        event.remove(engine, "before_cursor_execute", note)
    assert texts(card) == [TARTS]
    assert any("guide_passages" in s for s in statements)
    assert [s for s in statements if "embedding" in s] == []


@pytest.mark.anyio
async def test_the_first_question_about_a_place_does_not_wait_for_vectors(
    sessions: Sessions, make: Make
) -> None:
    await store(sessions)
    fake = Fake()
    fake.hold_passages = threading.Event()
    vectors = make(fake)
    card = await asyncio.wait_for(ask(sessions, "custard tarts", vectors), 2)
    assert texts(card) == [TARTS]
    assert fake.questions == []  # nothing to compare it with yet
    assert await embeddings(sessions) == [None] * 5
    fake.hold_passages.set()
    await vectors.settle()
    assert [list(v) for v in await embeddings(sessions)] == [
        meaning(t, 100) for batch in fake.batches for t in batch
    ]


@pytest.mark.anyio
async def test_passages_stored_while_off_are_found_by_meaning_from_the_next_question(
    sessions: Sessions, make: Make
) -> None:
    await store(sessions)
    assert texts(await ask(sessions, BY_MEANING, None)) == []
    vectors = make(Fake())
    assert texts(await ask(sessions, BY_MEANING, vectors)) == []  # this one starts the vectors
    await vectors.settle()
    card = await ask(sessions, BY_MEANING, vectors)
    assert (card.state, texts(card)) == ("filled", [TARTS])


@pytest.mark.anyio
async def test_a_passage_with_no_vector_is_still_found_by_text(
    sessions: Sessions, make: Make
) -> None:
    await store(sessions)
    vectors = make(Fake())
    await filled(sessions, vectors)
    async with sessions() as session, session.begin():
        row = GuidePassageRow.text == TARTS
        await session.execute(update(EMBEDDING.table).where(row).values(embedding=None))
    assert texts(await ask(sessions, "custard tarts", vectors)) == [TARTS]


@pytest.mark.anyio
async def test_a_passage_found_by_text_and_by_meaning_comes_first(
    sessions: Sessions, make: Make
) -> None:
    """Text finds "Trams climb the hills." and "Lisbon sits on hills." (both hold "hills"); only
    the trams passage is also found by meaning ("tram"), so it has two ranks and comes first."""
    await store(sessions)
    vectors = make(Fake())
    await filled(sessions, vectors)
    card = await ask(sessions, "hills by tram", vectors)
    assert texts(card)[0] == "Trams climb the hills."
    assert "Lisbon sits on hills." in texts(card)


@pytest.mark.anyio
@pytest.mark.parametrize(("lowest", "quoted"), [(0.59, [TARTS]), (0.61, [])])
async def test_only_passages_alike_enough_are_quoted(
    lowest: float, quoted: list[str], sessions: Sessions, make: Make
) -> None:
    """Working: the question points along (1, 0) and the tarts passage along (3, 4), so their
    cosine similarity is (1*3 + 0*4) / (1 * 5) = 0.6. Every other passage is at 0.
    Source: cosine similarity, as pgvector's <=> gives 1 minus it
    (https://github.com/pgvector/pgvector#distances).
    """

    class Angled(Fake):
        def passages(self, texts: Sequence[str]) -> list[list[float]]:
            angled = [3.0, 4.0] + [0.0] * (DIMENSIONS - 2)
            return [angled if "tarts" in t else direction(100) for t in texts]

        def question(self, text: str) -> list[float]:
            return direction(0)

    await store(sessions)
    vectors = make(Angled(), min_similarity=lowest)
    await filled(sessions, vectors)
    card = await ask(sessions, BY_MEANING, vectors)
    assert (card.state, texts(card)) == ("filled" if quoted else "empty", quoted)


@pytest.mark.anyio
async def test_meaning_keeps_to_one_place_and_to_words_that_can_be_quoted(
    sessions: Sessions, make: Make
) -> None:
    await store(sessions)
    vectors = make(Fake())
    await filled(sessions, vectors)
    await filled(sessions, vectors, "Q220")
    assert texts(await ask(sessions, BY_MEANING, vectors)) == [TARTS]  # not Rome's pastry
    # The Drink passage means "nightlife" and says "safe": never quoted.
    assert texts(await ask(sessions, "Is there nightlife?", vectors)) == []


@pytest.mark.anyio
async def test_a_quote_found_by_meaning_has_its_credit_date_and_link(
    sessions: Sessions, make: Make
) -> None:
    await store(sessions)
    vectors = make(Fake())
    await filled(sessions, vectors)
    by_meaning = await ask(sessions, BY_MEANING, vectors)
    by_text = await ask(sessions, "custard tarts", None)
    assert by_meaning.passages == by_text.passages
    assert by_meaning.sources == by_text.sources


@pytest.mark.anyio
async def test_a_question_with_no_word_in_it_finds_nothing(sessions: Sessions, make: Make) -> None:
    await store(sessions)
    fake = Fake()
    vectors = make(fake)
    await filled(sessions, vectors)
    for question in ("", "  ", "?! -"):
        assert (await ask(sessions, question, vectors)).state == "empty"
    assert fake.questions == []


@pytest.mark.anyio
async def test_a_model_that_fails_to_load_falls_back_to_text_and_warns_once(
    sessions: Sessions,
) -> None:
    await store(sessions)
    good = GuideVectors(Fake)
    await filled(sessions, good)
    await good.close()
    loads = []

    def missing() -> Embedder:
        loads.append(1)
        raise FileNotFoundError("no model here")

    vectors = GuideVectors(missing)
    with structlog.testing.capture_logs() as logs:
        for _ in range(2):
            assert texts(await ask(sessions, "custard tarts", vectors)) == [TARTS]
        await vectors.settle()
    await vectors.close()
    assert loads == [1]
    assert [entry["event"] for entry in logs] == ["guide_vectors_unavailable"]
    assert logs[0]["error"] == "FileNotFoundError"
    assert "custard" not in str(logs)


@pytest.mark.anyio
async def test_questions_at_once_report_one_fault_for_a_model_that_fails_to_load() -> None:
    """Both are queued before the load fails, so the second meets a model known not to load."""
    loads = []
    both_asked = threading.Event()

    def missing() -> Embedder:
        loads.append(1)
        both_asked.wait(5)
        raise FileNotFoundError("no model here")

    vectors = GuideVectors(missing)
    with structlog.testing.capture_logs() as logs:
        asked = [asyncio.create_task(vectors.question(q)) for q in ("one", "two")]
        await until(lambda: vectors._thread._work_queue.qsize() == 1)
        both_asked.set()
        made = await asyncio.gather(*asked)
    await vectors.close()
    assert made == [None, None]
    assert loads == [1]
    assert [entry["error"] for entry in logs] == ["FileNotFoundError"]


@pytest.mark.anyio
async def test_a_broken_model_falls_back_to_text_and_warns_once(
    sessions: Sessions, make: Make
) -> None:
    await store(sessions)
    fake = Fake()
    vectors = make(fake)
    await filled(sessions, vectors)
    fake.fails = RuntimeError("custard tarts broke it")
    with structlog.testing.capture_logs() as logs:
        for _ in range(2):
            assert texts(await ask(sessions, "custard tarts", vectors)) == [TARTS]
        await vectors.settle()
    assert [entry["event"] for entry in logs] == ["guide_vectors_unavailable"]
    assert "custard" not in str(logs)


@pytest.mark.anyio
async def test_a_slow_model_falls_back_to_text_and_is_not_queued_behind(
    sessions: Sessions, make: Make
) -> None:
    await store(sessions)
    fake = Fake()
    vectors = make(fake, limit=0.05)
    await filled(sessions, vectors)
    fake.hold_question = threading.Event()
    with structlog.testing.capture_logs() as logs:
        for _ in range(2):
            card = await asyncio.wait_for(ask(sessions, "custard tarts", vectors), 2)
            assert texts(card) == [TARTS]
    assert len(fake.questions) == 1  # the second did not wait behind the first
    assert [entry["event"] for entry in logs] == ["guide_vectors_unavailable"]
    assert logs[0]["error"] == "slow"
    fake.hold_question.set()


@pytest.mark.anyio
async def test_vectors_that_fail_to_be_made_leave_the_passages_to_text(
    sessions: Sessions, make: Make
) -> None:
    await store(sessions)
    fake = Fake()
    fake.fails = MemoryError()
    vectors = make(fake)
    with structlog.testing.capture_logs() as logs:
        for _ in range(2):
            await filled(sessions, vectors)
    assert [entry["event"] for entry in logs] == ["guide_vectors_unavailable"]
    assert await embeddings(sessions) == [None] * 5


@pytest.mark.anyio
async def test_vectors_are_made_off_the_event_loop_one_batch_at_a_time(
    sessions: Sessions, make: Make
) -> None:
    long = Page("Lisbon", "==Eat==\n" + "\n\n".join(f"Dish {n}." for n in range(BATCH * 2 + 1)))
    wiki = Wiki({"Q597": long, "Q220": ROME_PAGE})
    async with wiki.client() as client:
        for place in (LISBON, ROME):
            await ensure_guide(place, client=client, sessions=sessions)
    fake = Fake()
    vectors = make(fake)
    for place_id in ("Q597", "Q220", "Q597"):  # the same place twice is made once
        vectors.fill_later(place_id, sessions)
    await vectors.settle()
    assert sorted(len(b) for b in fake.batches) == [1, 1, BATCH, BATCH]
    assert fake.most_running == 1
    assert threading.current_thread().name not in fake.threads


@pytest.mark.block_network
def test_a_missing_model_is_never_downloaded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real loader, pointed at an empty folder, with the network blocked."""
    from fastembed.common.model_management import ModelManagement

    downloads: list[object] = []
    monkeypatch.setattr(
        ModelManagement, "download_files_from_huggingface", lambda *a, **k: downloads.append(a)
    )
    with pytest.raises(Exception, match=r"model_optimized|tokenizer|config"):
        FastEmbedder(tmp_path)
    assert downloads == []
    assert list(tmp_path.iterdir()) == []


def test_the_image_fetches_the_model_at_one_revision_with_checksums() -> None:
    dockerfile = (Path(__file__).parents[2] / "Dockerfile").read_text()
    adds = [line for line in dockerfile.splitlines() if "huggingface.co" in line]
    revisions = set()
    for line in adds:
        match = re.fullmatch(
            r"ADD --checksum=sha256:[0-9a-f]{64} --chmod=444 "
            r"https://huggingface\.co/Qdrant/bge-small-en-v1\.5-onnx-Q"
            r"/resolve/([0-9a-f]{40})/(\S+) /",
            line,
        )
        assert match, line
        revisions.add(match[1])
    assert len(revisions) == 1
    assert {line.split()[-2].rsplit("/", 1)[1] for line in adds} == {
        "config.json",
        "model_optimized.onnx",
        "special_tokens_map.json",
        "tokenizer.json",
        "tokenizer_config.json",
    }
    assert "GUIDE_MODEL_DIR=/app/models/bge-small-en-v1.5" in dockerfile
    assert "COPY --from=guide-model / /app/models/bge-small-en-v1.5" in dockerfile


@pytest.mark.live
def test_the_real_model_puts_a_passage_that_means_the_question_first() -> None:
    """Needs the model files (`make guide-model`); no network."""
    model = FastEmbedder(Settings(_env_file=None).guide_model_dir)
    tarts, trams = model.passages(["Bakeries sell custard tarts.", "Trams climb the hills."])
    question = model.question("Where can I get something sweet to eat?")
    assert len(question) == DIMENSIONS

    def alike(other: list[float]) -> float:
        return sum(a * b for a, b in zip(question, other, strict=True))

    assert alike(tarts) > alike(trams)


async def until(true: Callable[[], bool]) -> None:
    """Let the event loop run until `true` holds."""
    async with asyncio.timeout(5):
        while not true():  # noqa: ASYNC110 - what is waited for sets no event
            await asyncio.sleep(0.01)


async def seed(sessions: Sessions, place_id: str) -> None:
    async with sessions() as session, session.begin():
        day, now = date(2026, 12, 1), datetime.now(UTC)
        session.add(
            Guide(place_id=place_id, title=place_id, revision=1, revised_on=day, fetched_at=now)
        )
        await session.flush()
        session.add(
            GuidePassageRow(
                place_id=place_id, position=0, section="Eat", heading="Eat", text="Dish."
            )
        )


@pytest.mark.anyio
async def test_a_cancelled_question_leaves_no_error_for_asyncio_to_log() -> None:
    """asyncio logs a future's unread error, message and all, when the future is dropped."""
    fake = Fake()
    fake.hold_question = threading.Event()
    fake.fails = RuntimeError("custard tarts, the traveller's words")
    vectors = GuideVectors(lambda: fake)
    loop = asyncio.get_running_loop()
    reported: list[dict[str, Any]] = []
    before = loop.get_exception_handler()
    loop.set_exception_handler(lambda _, context: reported.append(context))
    try:
        asking = asyncio.create_task(vectors.question("custard tarts"))
        await until(fake.entered.is_set)
        asking.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asking
        fake.hold_question.set()
        vectors._thread.submit(lambda: None).result(5)  # the model has raised
        await asyncio.sleep(0.01)
        await vectors.close()
        del asking, vectors
        gc.collect()
    finally:
        loop.set_exception_handler(before)
    assert reported == []


@pytest.mark.anyio
async def test_a_question_waits_behind_one_batch_however_many_places_are_filling(
    sessions: Sessions, make: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    places = ["Q1", "Q2", "Q3"]
    for place_id in places:
        await seed(sessions, place_id)
    ready: list[str] = []  # each fill that has read its passages and next wants the model
    real = module._passage_text

    def reading(section: str, heading: str, text: str) -> str:
        ready.append(text)
        return real(section, heading, text)

    monkeypatch.setattr(module, "_passage_text", reading)
    fake = Fake()
    fake.hold_passages = threading.Event()
    vectors = make(fake)
    for place_id in places:
        vectors.fill_later(place_id, sessions)
    await until(lambda: len(ready) == len(places) and fake.entered.is_set())
    asking = asyncio.create_task(vectors.question("sweet"))
    await asyncio.sleep(0)  # the question is now in the thread's queue
    fake.hold_passages.set()
    assert await asking is not None
    await vectors.settle()
    assert fake.order == ["batch", "question", "batch", "batch"]


@pytest.mark.anyio
async def test_a_question_that_ran_out_of_time_before_starting_never_runs(
    sessions: Sessions, make: Make
) -> None:
    await seed(sessions, "Q1")
    fake = Fake()
    fake.hold_passages = threading.Event()
    vectors = make(fake, limit=0.05)
    vectors.fill_later("Q1", sessions)
    await until(fake.entered.is_set)
    assert await vectors.question("too late") is None
    fake.hold_passages.set()
    await vectors.settle()
    assert await vectors.question("sweet") is not None
    assert fake.questions == ["sweet"]


@pytest.mark.anyio
async def test_each_kind_of_fault_is_warned_of_once(make: Make) -> None:
    fake = Fake()
    fake.hold_question = threading.Event()
    vectors = make(fake, limit=0.05)
    with structlog.testing.capture_logs() as logs:
        assert await vectors.question("one") is None
        fake.hold_question.set()
        await until(lambda: vectors._late is None or vectors._late.done())
        vectors._limit = 5
        fake.fails = RuntimeError("broken")
        for question in ("two", "three"):
            assert await vectors.question(question) is None
    assert [entry["error"] for entry in logs] == ["slow", "RuntimeError"]


@pytest.mark.anyio
async def test_a_closed_model_answers_no_question() -> None:
    fake = Fake()
    fake.hold_question = threading.Event()
    vectors = GuideVectors(lambda: fake)
    running = asyncio.create_task(vectors.question("running"))
    await until(fake.entered.is_set)
    queued = asyncio.create_task(vectors.question("queued"))
    await asyncio.sleep(0)
    await vectors.close()
    fake.hold_question.set()
    assert (await running) is None
    assert (await queued) is None
    with structlog.testing.capture_logs() as logs:
        assert await vectors.question("after") is None
    assert logs == []
    assert fake.questions == ["running"]


@pytest.mark.anyio
async def test_a_database_fault_in_the_search_by_meaning_keeps_the_text_result(
    database_url: str,
) -> None:
    """The vector column is dropped inside a transaction that is rolled back. Every session is on
    its one connection, so a failed statement left open would break the reads that follow."""
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        shared = async_sessionmaker(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        await store(shared)
        async with shared() as session, session.begin():
            await session.execute(text("ALTER TABLE guide_passages DROP COLUMN embedding"))
        vectors = GuideVectors(Fake)
        with structlog.testing.capture_logs() as logs:
            card = await ask(shared, "custard tarts", vectors)
        assert (card.state, texts(card)) == ("filled", [TARTS])
        assert [(entry["event"], entry["error"]) for entry in logs] == [
            ("guide_meaning_not_searched", "ProgrammingError")
        ]
        assert "custard" not in str(logs)
        async with shared() as session, session.begin():  # a later write still commits
            await session.execute(update(Guide).values(title="Lisbon"))
        with structlog.testing.capture_logs() as logs:
            await filled(shared, vectors)
        assert [entry["event"] for entry in logs] == ["guide_vectors_not_stored"]
        await vectors.close()
        await transaction.rollback()
    await engine.dispose()
