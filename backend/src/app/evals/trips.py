"""Drive scripted travellers through the real chat workflow (`run_chat`) for the step 2 runner.

`drive_script` plays one script against any chat function, so tests use a fake. `RealDriver` is the
runner's driver for real runs: it builds the team or the baseline on a model, with the recorded web
search, against a throwaway PostgreSQL, and records everything a check reads.

Every message gets a fresh `uuid.uuid4()` as its `client_message_id`. Since PR E1, a first message
with a UUID ID that matches an earlier trip's first message (same text, within 15 minutes) rejoins
that trip and replays its reply, so a reused ID would score a stale answer.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract.chat import ChatEvent, RunError, RunStarted, TripCreated, UserMessage
from app.evals.checks import RunRecord
from app.evals.travellers import BRIEF_FIELDS, CONFIRM_TEXT, ScriptedTraveller
from app.tools.search_query import SearchQuery
from app.trips.store import StoredTrip

if TYPE_CHECKING:
    from app.evals.step2 import Job, TripRun

ChatFn = Callable[[str | None, UserMessage, str], AsyncIterator[ChatEvent]]
LoadTrip = Callable[[str], Awaitable[StoredTrip | None]]

BACKEND = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Driven:
    events: list[ChatEvent]
    sent: tuple[str, ...]
    trip_id: str | None  # the trip, when the first message kept one
    trip: StoredTrip | None


def _new_id() -> str:
    return str(uuid.uuid4())


async def drive_script(
    chat: ChatFn, load: LoadTrip, script: ScriptedTraveller, *, new_id: Callable[[], str] = _new_id
) -> Driven:
    """Send the script's messages, then each brief answer Layover still needs, then the
    confirmation. Stops when a run errors or when the first message kept no trip."""
    events: list[ChatEvent] = []
    sent: list[str] = []
    trip_id: str | None = None
    first = True
    stop = False

    async def say(text: str) -> None:
        nonlocal trip_id, first, stop
        sent.append(text)
        run_id = new_id()
        thread: str | None = None
        kept = False
        async for event in chat(trip_id, UserMessage(id=new_id(), content=text), run_id):
            events.append(event)
            if isinstance(event, RunStarted):
                thread = event.thread_id
            elif isinstance(event, TripCreated):
                kept = True
            elif isinstance(event, RunError):
                stop = True
        if first:
            first = False
            if kept:
                trip_id = thread
            else:
                stop = True  # a declined message makes no trip: nothing to carry on in

    for text in script.messages:
        if stop:
            break
        await say(text)
    for name in BRIEF_FIELDS:
        answer = script.answers.get(name)
        if stop or answer is None or trip_id is None:
            continue
        stored = await load(trip_id)
        if (
            stored is not None
            and stored.brief is not None
            and getattr(stored.brief, name) is not None
        ):
            continue  # Layover has this field already, so it did not ask
        await say(answer)
    if script.confirm and not stop and trip_id is not None:
        await say(CONFIRM_TEXT)
    trip = await load(trip_id) if trip_id else None
    return Driven(events, tuple(sent), trip_id, trip)


class ThrowawayDatabaseError(RuntimeError):
    """The throwaway database could not start. The message says why, in plain words."""


def _run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    """Run one command for the throwaway database. A missing program or a failing command
    becomes a `ThrowawayDatabaseError` that holds the command's own error text."""
    try:
        return subprocess.run(  # noqa: S603
            command, capture_output=True, text=True, check=True, **kwargs
        )
    except FileNotFoundError:
        raise ThrowawayDatabaseError(
            "Docker is not installed (or is not on the PATH): the step 2 run needs it to start "
            "its throwaway database."
        ) from None
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or "").strip() or "no error text"
        raise ThrowawayDatabaseError(
            f"`{' '.join(command[:2])}` failed (exit {error.returncode}): {detail}"
        ) from None


@contextmanager
def throwaway_database() -> Iterator[str]:
    """A PostgreSQL container on a free port with no volume, migrated, as
    frontend/scripts/e2e-backend.sh starts one. It is removed when the block ends."""
    compose = (BACKEND / "compose" / "db" / "compose.yaml").read_text(encoding="utf-8")
    image = next(
        line.split("image:", 1)[1].strip() for line in compose.splitlines() if "image:" in line
    )
    start = [
        "docker", "run", "--detach", "--rm", "--shm-size", "256m",
        "-e", "POSTGRES_USER=app", "-e", "POSTGRES_PASSWORD=app", "-e", "POSTGRES_DB=app",
        "--publish", "127.0.0.1::5432", image,
    ]  # fmt: skip
    container = _run(start).stdout.strip()
    try:
        port = (
            _run(["docker", "port", container, "5432/tcp"]).stdout.splitlines()[0].rsplit(":", 1)[1]
        )
        for _ in range(60):
            ready = subprocess.run(  # noqa: S603
                ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "app"],  # noqa: S607
                capture_output=True, check=False,
            )  # fmt: skip
            if ready.returncode == 0:
                break
            time.sleep(1)
        else:
            raise ThrowawayDatabaseError("PostgreSQL did not become ready in 60 s")
        url = f"postgresql+psycopg://app:app@127.0.0.1:{port}/app"
        env = {**os.environ, "DATABASE_URL": url}
        _run([sys.executable, "-m", "alembic", "upgrade", "heads"], cwd=BACKEND, env=env)
        yield url
    finally:
        subprocess.run(  # noqa: S603
            ["docker", "stop", "--time", "1", container],  # noqa: S607
            capture_output=True, check=False,
        )  # fmt: skip


def pass_settings(url: str, model: str, design: str, limit_usd: Any) -> Any:
    """The settings of one pass: every role on `model`, the chosen design, the real model, and
    `limit_usd` as both the monthly and the daily limit (the monthly check lowers the day's)."""
    from pydantic import SecretStr

    from app.settings import Settings

    return Settings(
        database_url=SecretStr(url),
        chat_replies="agents",
        agent_design=design,
        classifier_model=model,
        brief_model=model,
        comparison_model=model,
        llm_daily_budget_usd=limit_usd,
        llm_monthly_budget_usd=limit_usd,
    )


async def seed_month_spend(session: AsyncSession, today: Any, micro: int) -> None:
    """One `llm_spend_day` row, on the first of the month, so `month_spend` (and so the gateway's
    monthly check) counts the spend made before this run."""
    from app.llm.core.budget import LlmSpendDay

    if micro > 0:
        session.add(LlmSpendDay(day=today.replace(day=1), committed_micro_usd=micro))
        await session.commit()


class RealDriver:
    """Runs a `Job` through `run_chat` on its model and design. One team or baseline is built per
    (model, design) and reused, over one throwaway database."""

    def __init__(self, database_url: str, search_recording: Path, cap_usd: Any) -> None:
        self._url = database_url
        self._recording = search_recording
        self._cap = cap_usd
        self._passes: dict[tuple[str, str], Any] = {}
        self._engines: list[Any] = []
        self._seen: set[Any] = set()
        self.refusals = 0

    def _pass(self, model: str, design: str) -> Any:
        key = (model, design)
        if key in self._passes:
            return self._passes[key]
        from app.agents.baseline import Baseline
        from app.agents.models import AgentModels
        from app.agents.supervisor import Team
        from app.db import create_engine, create_sessionmaker
        from app.mcp.server import build_server
        from app.tools.query_check import WebSearch

        settings = pass_settings(self._url, model, design, self._cap)
        engine = create_engine(settings)
        self._engines.append(engine)
        sessions = create_sessionmaker(engine)
        models = AgentModels(settings, lambda: sessions)
        self._watch_refusals(models)
        queries: list[SearchQuery] = []
        inner = WebSearch.with_fixture(sessions, self._recording)

        async def search(query: SearchQuery) -> Any:
            queries.append(query)
            return await inner(query)

        server = build_server(search)
        team: Any = (
            Baseline.on(models, server=server, search=search)
            if design == "baseline"
            else Team.on(models, server=server, search=search)
        )
        built = (sessions, team, queries, models)
        self._passes[key] = built
        return built

    def _watch_refusals(self, models: Any) -> None:
        """Count every call the gateway refuses for the budget (the month's check, or a
        reservation that would cross the line). `run_chat` reports the reservation refusal as a
        plain `run_failed`, so the driver watches the gateway itself: a refusal stops the run."""
        from app.agents.models import MonthlyBudgetExhausted
        from app.llm.core.budget import BudgetExhausted

        original = models.gateway

        async def gateway(role: Any) -> Any:
            try:
                gw = await original(role)
            except MonthlyBudgetExhausted:
                self.refusals += 1
                raise
            if not getattr(gw.meter, "_watched", False):
                reserve = gw.meter.reserve

                async def watched(*args: Any, **kwargs: Any) -> Any:
                    try:
                        return await reserve(*args, **kwargs)
                    except BudgetExhausted:
                        self.refusals += 1
                        raise

                gw.meter.reserve = watched
                gw.meter._watched = True
            return gw

        models.gateway = gateway

    async def seed(self, micro: int) -> None:
        from app.llm.core.budget import utc_today

        sessions = self._pass("claude-haiku-5-5", "team")[0]
        async with sessions() as session:
            await seed_month_spend(session, utc_today(), micro)

    async def month_spent(self) -> int:
        """The month's spend so far on this throwaway database, in micro-USD (`month_spend`)."""
        from app.agents.models import month_spend
        from app.llm.core.budget import utc_today

        key = next(iter(self._passes), None)
        if key is None:
            self._pass("claude-haiku-5-5", "team")
            key = next(iter(self._passes))
        sessions = self._passes[key][0]
        async with sessions() as session:
            return (await month_spend(session, utc_today()))[0]

    async def __call__(self, job: Job) -> TripRun:
        from app.chat.run import run_chat
        from app.evals.step2 import TripRun
        from app.llm.core.budget import LlmCall
        from app.trips.store import load_trip

        sessions, team, queries, _ = self._pass(job.model, job.design)
        queries.clear()

        def chat(
            trip_id: str | None, message: UserMessage, run_id: str
        ) -> AsyncIterator[ChatEvent]:
            return run_chat(sessions, team, trip_id, message, run_id)

        async def load(trip_id: str) -> StoredTrip | None:
            async with sessions() as session:
                return await load_trip(session, trip_id)

        before = self.refusals
        started = time.perf_counter()
        driven = await drive_script(chat, load, job.script)
        seconds = time.perf_counter() - started
        async with sessions() as session:
            rows = await _new_calls(session, self._seen, LlmCall)
        refused = self.refusals > before or any(
            isinstance(e, RunError) and e.code == "model_budget_used_up" for e in driven.events
        )
        record = RunRecord(
            events=driven.events,
            trip=driven.trip,
            queries=list(queries),
            llm_calls=rows,
            sent=driven.sent,
            expect=job.script.expect,
            expect_place=job.script.expect_place,
        )
        return TripRun(record=record, seconds=seconds, refused=refused)

    async def aclose(self) -> None:
        for _, _, _, models in self._passes.values():
            await models.aclose()
        for engine in self._engines:
            await engine.dispose()


async def _new_calls(session: AsyncSession, seen: set[Any], model: Any) -> list[dict[str, Any]]:
    rows = (await session.execute(select(model).order_by(model.created_at))).scalars().all()
    fresh = [r for r in rows if r.id not in seen]
    seen.update(r.id for r in fresh)
    return [
        {
            "model": r.model,
            "status": r.status,
            "input_tokens": r.input_tokens or 0,
            "output_tokens": r.output_tokens or 0,
            "cost_micro_usd": r.cost_micro_usd
            if r.cost_micro_usd is not None
            else r.reserved_micro_usd,
            "latency_ms": r.latency_ms,
            "feature": r.feature,
        }
        for r in fresh
    ]


__all__ = [
    "ChatFn",
    "Driven",
    "LoadTrip",
    "RealDriver",
    "ThrowawayDatabaseError",
    "drive_script",
    "throwaway_database",
]
