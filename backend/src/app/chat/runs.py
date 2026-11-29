"""One run per trip at a time.

The guard is a set of trip IDs in this process's memory, so it only keeps runs apart inside one
process (a set rather than an `asyncio.Lock`, because a lock's `acquire` must be awaited and a
second run has to be refused at once, not queued). Layover runs one process per container
(.claude/rules/fastapi.md); with more than one, a second run for the same trip could start in
another process. The store's row lock (`app.trips.store`) still keeps saved messages in order.
PR B's real run reuses `acquire_run`.
"""

from __future__ import annotations

_running: set[str] = set()


class RunInProgress(Exception):
    """The trip already has a run streaming."""


class RunLease:
    """The right to run one trip. `release` is safe to call more than once."""

    def __init__(self, trip_id: str) -> None:
        self._trip_id: str | None = trip_id

    def release(self) -> None:
        trip_id, self._trip_id = self._trip_id, None
        if trip_id is not None:
            _running.discard(trip_id)


def acquire_run(trip_id: str) -> RunLease:
    """Take the trip at once or raise RunInProgress. There is no `await` between the check and the
    take, so two requests can't both get it."""
    if trip_id in _running:
        raise RunInProgress(trip_id)
    _running.add(trip_id)
    return RunLease(trip_id)
