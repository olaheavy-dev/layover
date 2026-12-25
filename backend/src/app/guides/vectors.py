"""Searching guides by meaning (issue #437, design 6d), with vectors made on Layover's own server
by `fastembed` (https://github.com/qdrant/fastembed/blob/v0.10.0/README.md). No question leaves
Layover to be turned into a vector, and none is logged.

`GUIDE_VECTORS` turns it on; off, `guide_vectors` gives None and `fastembed` is never imported.

A passage gets its vector in the background, after a question about its place: that question, and
any asked before the vector is saved, is answered by text. A model that is missing, broken or slow
is never waited for: text answers, and one warning is logged for each kind of fault.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from fractions import Fraction
from functools import partial
from pathlib import Path
from typing import Protocol

import structlog
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.guides.models import EMBEDDING, GuidePassageRow
from app.settings import Settings

log = structlog.get_logger()

MODEL = "BAAI/bge-small-en-v1.5"
# Put before a question, not a passage, as the model's authors suggest for finding passages with a
# short question (https://huggingface.co/BAAI/bge-small-en-v1.5). fastembed does not add it.
QUESTION_PREFIX = "Represent this sentence for searching relevant passages: "
DIMENSIONS = 384
# Passages made into vectors at one time. Only one batch is queued at a time, however many places
# are being filled, so a question waits behind at most that batch and any questions before it. 8
# halves that wait against 16, for about the same memory (measured with one guide being embedded,
# register 25 Dec 2026).
BATCH = 8
# The longest a question waits for its vector before text answers alone, in seconds.
QUESTION_LIMIT = 2.0
# The least cosine similarity, of a question to a passage, at which meaning finds the passage.
# Meaning finds something for any question, so this is set just above the most alike passage for
# any of the nine questions the guides cannot answer (0.636, docs/evaluations/guide-search.json).
MIN_SIMILARITY = 0.64

# Reciprocal rank fusion's constant, as its authors set it (Cormack, Clarke and Buettcher, SIGIR
# 2009, https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf).
RANK_CONSTANT = 60


def join_ranks(lists: Sequence[Sequence[int]], k: int = RANK_CONSTANT) -> list[int]:
    """One ranking from several (reciprocal rank fusion): an ID scores 1 / (k + its rank, from 1)
    in each list that holds it. Equal scores keep the order first seen, the first list first."""
    scores: defaultdict[int, Fraction] = defaultdict(Fraction)
    for ranked in lists:
        for rank, item in enumerate(dict.fromkeys(ranked), start=1):
            scores[item] += Fraction(1, k + rank)
    # A dict keeps the order first seen, and `sorted` keeps it for equal scores.
    return sorted(scores, key=lambda item: scores[item], reverse=True)


class Embedder(Protocol):
    def passages(self, texts: Sequence[str]) -> list[list[float]]: ...

    def question(self, text: str) -> list[float]: ...


class FastEmbedder:
    """The model in a folder of files. It is loaded from there and nowhere else: with a file
    missing it fails, and nothing is downloaded."""

    def __init__(self, model_dir: Path) -> None:
        from fastembed import TextEmbedding  # only with the switch on

        self._model = TextEmbedding(
            MODEL, specific_model_path=str(model_dir), local_files_only=True
        )

    def passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.passage_embed(list(texts), batch_size=BATCH)]

    def question(self, text: str) -> list[float]:
        [vector] = self._model.query_embed(QUESTION_PREFIX + text)
        return [float(x) for x in vector]


def _passage_text(section: str, heading: str, text: str) -> str:
    """What a passage's vector is made from: its headings and its words."""
    headings = heading if section == heading else f"{section}: {heading}"
    return f"{headings}\n{text}"


class GuideVectors:
    """The model and the one thread that runs it, for the whole process. The model is loaded when
    first used."""

    def __init__(
        self,
        load: Callable[[], Embedder],
        *,
        limit: float = QUESTION_LIMIT,
        min_similarity: float = MIN_SIMILARITY,
    ) -> None:
        self.min_similarity = min_similarity
        self._load = load
        self._limit = limit
        # One thread: vectors are made off the event loop, one call at a time.
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="guide-vectors")
        self._embedder: Embedder | None = None
        self._load_error: Exception | None = None  # not tried again until a restart
        self._closed = False
        self._warned: set[str] = set()
        self._late: asyncio.Future[list[float]] | None = None  # running past its question
        self._filling: dict[str, asyncio.Task[None]] = {}
        self._turns: tuple[asyncio.AbstractEventLoop, asyncio.Lock] | None = None

    def _model(self) -> Embedder:
        """Runs on the model's thread."""
        if self._embedder is None:
            if self._load_error is not None:
                raise self._load_error  # the same error, so one fault is warned of once
            try:
                self._embedder = self._load()
            except Exception as error:
                self._load_error = error
                raise
        return self._embedder

    def _warn(self, error: str) -> None:
        """One warning for each kind of fault: an early slow answer hides no later broken model."""
        if error not in self._warned:
            self._warned.add(error)
            # The error's type only: its message could quote what was being embedded.
            log.warning("guide_vectors_unavailable", error=error)

    async def question(self, text: str) -> list[float] | None:
        """The question's vector, or None when the model is missing, broken, slow or closed."""
        late = self._late is not None and not self._late.done()
        if self._closed or self._load_error is not None or late:
            return None
        job = self._thread.submit(lambda: self._model().question(text))
        call = asyncio.wrap_future(job)
        # Read its error, however this question ends: asyncio logs an unread one with its message,
        # which could quote the question.
        call.add_done_callback(lambda c: None if c.cancelled() else c.exception())
        try:
            done, _ = await asyncio.wait({call}, timeout=self._limit)
        except asyncio.CancelledError:
            self._abandon(job, call)
            raise
        if self._closed:
            return None
        if not done:
            self._abandon(job, call)
            self._warn("slow")
            return None
        error = call.exception()
        if error is not None:
            self._warn(type(error).__name__)
            return None
        return call.result()

    def _abandon(self, job: Future[list[float]], call: asyncio.Future[list[float]]) -> None:
        """Drop a call nobody waits for. One not yet started never runs. One already running cannot
        be stopped, so no other question is queued behind it."""
        if not job.cancel():
            self._late = call

    def fill_later(self, place_id: str, sessions: async_sessionmaker[AsyncSession]) -> None:
        """Start making the vectors the place's passages lack, unless that is already running.
        Nothing waits for it."""
        if self._closed or self._load_error is not None or place_id in self._filling:
            return
        task = asyncio.get_running_loop().create_task(self._fill(place_id, sessions))
        self._filling[place_id] = task
        task.add_done_callback(lambda _: self._filling.pop(place_id, None))

    async def _fill(self, place_id: str, sessions: async_sessionmaker[AsyncSession]) -> None:
        lacking = (
            select(
                GuidePassageRow.id,
                GuidePassageRow.section,
                GuidePassageRow.heading,
                GuidePassageRow.text,
            )
            .where(GuidePassageRow.place_id == place_id, EMBEDDING.is_(None))
            .order_by(GuidePassageRow.position)
            .limit(BATCH)
        )
        try:
            while True:
                async with sessions() as session:
                    rows = (await session.execute(lacking)).all()
                if not rows:
                    return
                texts = [_passage_text(r.section, r.heading, r.text) for r in rows]
                # No session is held while the model works.
                async with self._turn():
                    made = await asyncio.get_running_loop().run_in_executor(
                        self._thread, partial(self._passages, texts)
                    )
                async with sessions() as session, session.begin():
                    # By row: a passage a newer guide has replaced is simply not there.
                    for row, vector in zip(rows, made, strict=True):
                        one = update(EMBEDDING.table).where(EMBEDDING.table.c.id == row.id)
                        await session.execute(one.values(embedding=vector))
        except SQLAlchemyError as error:
            log.error("guide_vectors_not_stored", error=type(error).__name__)
        except Exception as error:  # nothing waits for this task, so nothing else would see it
            self._warn(type(error).__name__)

    def _turn(self) -> asyncio.Lock:
        """Held while a batch is queued or running, so one place's batch is queued at a time and
        the places take turns. A lock belongs to one event loop."""
        loop = asyncio.get_running_loop()
        if self._turns is None or self._turns[0] is not loop:
            self._turns = (loop, asyncio.Lock())
        return self._turns[1]

    def _passages(self, texts: Sequence[str]) -> list[list[float]]:
        return self._model().passages(texts)

    async def settle(self) -> None:
        """Wait for the vectors being made now (tests and measurements)."""
        while self._filling:
            await asyncio.wait(set(self._filling.values()))

    async def close(self) -> None:
        """Stop. A question in flight or asked later gets None, so text answers it."""
        self._closed = True
        for task in list(self._filling.values()):
            task.cancel()
        await asyncio.gather(*self._filling.values(), return_exceptions=True)
        self._thread.shutdown(wait=False, cancel_futures=True)


def guide_vectors(settings: Settings) -> GuideVectors | None:
    """Search by meaning, or None with `GUIDE_VECTORS` off. Make one for the process."""
    if not settings.guide_vectors:
        return None
    return GuideVectors(lambda: FastEmbedder(settings.guide_model_dir))
