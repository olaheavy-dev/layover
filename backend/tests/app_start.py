"""One start-up limit for every test that starts the app (#311).

asgi-lifespan gives start-up 5 s of wall-clock time. The first start-up in a test process is the
slow one: it pays for one-off work (loading the database driver, building the model gateway,
reading and indexing the 2 MB place list). Measured on 13 Dec 2026 on the sandbox, that first
start-up took 3.5 s idle (1.5 s of CPU) and 4.98 s and 5.27 s with both cores busy; every later
start-up in the same process took 0.03 s. A busy shared sandbox (load average 10 to 50) went over
5 s. The limit is about 6 times the worst measured time. A start-up that really hangs still fails,
only later, and a test with a limit of its own can pass `limit`."""

from __future__ import annotations

from asgi_lifespan import LifespanManager
from asgi_lifespan._types import ASGIApp

START_UP_LIMIT = 30.0


def app_started(app: ASGIApp, *, limit: float = START_UP_LIMIT) -> LifespanManager:
    """`async with app_started(app) as manager:` runs the app's lifespan, like LifespanManager(app),
    with the shared limit for start-up and for shutdown."""
    return LifespanManager(app, startup_timeout=limit, shutdown_timeout=limit)
