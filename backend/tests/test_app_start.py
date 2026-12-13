"""The start-up limit every test that starts the app shares (tests/app_start.py, #311).

A fake app stands in for a slow start-up, so these tests never wait for real."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from tests.app_start import START_UP_LIMIT, app_started

pytestmark = pytest.mark.anyio


def slow_app(seconds: float) -> Any:
    """An ASGI app whose start-up takes `seconds` (a fake: no database, no model)."""

    async def app(scope: Any, receive: Any, send: Any) -> None:
        assert scope["type"] == "lifespan"
        await receive()  # lifespan.startup
        await asyncio.sleep(seconds)
        await send({"type": "lifespan.startup.complete"})
        await receive()  # lifespan.shutdown
        await send({"type": "lifespan.shutdown.complete"})

    return app


async def test_a_start_up_within_the_limit_passes() -> None:
    async with app_started(slow_app(0.05), limit=0.5):
        pass


async def test_a_start_up_beyond_the_limit_still_fails() -> None:
    with pytest.raises(TimeoutError):
        async with app_started(slow_app(0.5), limit=0.05):
            pass


async def test_the_shared_limit_is_above_the_default_that_failed_under_load() -> None:
    # Measured on 13 Dec 2026 (#311): a cold first start-up took 4.98 s and 5.27 s with the
    # sandbox's two cores busy, over asgi-lifespan's own default of 5 s. The limit keeps at least
    # twice that worst case, so lowering it back towards the default fails here.
    assert START_UP_LIMIT > 5.27 * 2


async def test_the_helper_gives_start_up_and_shutdown_the_shared_limit() -> None:
    # Without a `limit`, both waits use START_UP_LIMIT, not asgi-lifespan's default of 5 s.
    manager = app_started(slow_app(0))
    assert (manager.startup_timeout, manager.shutdown_timeout) == (START_UP_LIMIT, START_UP_LIMIT)
