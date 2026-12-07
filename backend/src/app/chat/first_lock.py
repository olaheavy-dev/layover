"""One first-message run per `client_message_id` at a time (#178).

A first message makes its trip only once the classifier has answered, so a "Try again" that
arrives while the first run is still going can't find the trip yet. Each first-message run holds a
Postgres advisory lock on a hash of its `client_message_id` for the whole run; a retry waits for
it (at most `LOCK_WAIT_SECONDS`), then looks the trip up. Past the wait it gets the run lease's
busy answer (`RunInProgress`), never a second trip.

Why a session-level lock on its own connection: a transaction-level lock (`pg_advisory_xact_lock`)
lives only as long as a transaction, and no transaction may stay open across a model call
(.claude/rules/fastapi.md). So the lock is `pg_advisory_lock`-style (session level) on a connection
of its own, in AUTOCOMMIT mode (no transaction is ever open on it), released in `release`. The
wait polls `pg_try_advisory_lock` rather than blocking in the database, so a cancelled request
leaves no query hanging. The connection is never returned to the pool: it is always invalidated and
closed (`_drop`), which drops the lock even if the unlock did not run.
"""

from __future__ import annotations

import asyncio
import hashlib
import time

import anyio
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.chat.runs import RunInProgress

log = structlog.get_logger()

LOCK_WAIT_SECONDS = 10.0
POLL_SECONDS = 0.05
# The longest the unlock, the invalidate and the close may each take. A half-open socket can leave
# any of them waiting for ever; the release is shielded from cancellation, so without a bound it
# would pin the run slot and the connection.
UNLOCK_SECONDS = 5.0


def lock_key(client_message_id: str) -> int:
    """A stable signed 64-bit key (Python's `hash()` changes between processes)."""
    digest = hashlib.sha256(client_message_id.encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


async def _drop(conn: AsyncConnection) -> None:
    """Invalidate, then close, the lock connection, so Postgres drops any lock it holds. Each step
    on its own, bounded by `UNLOCK_SECONDS`, so a failed or hung invalidate never skips the close.
    Never raises; a failure or a timeout is logged by the step and error type only. Callers shield
    it from cancellation."""
    for name, step in (("invalidate", conn.invalidate), ("close", conn.close)):
        try:
            with anyio.move_on_after(UNLOCK_SECONDS) as scope:
                await step()
        except Exception as exc:
            log.warning("first_message_close_failed", step=name, error=type(exc).__name__)
        else:
            if scope.cancelled_caught:
                log.warning("first_message_close_timed_out", step=name)


class FirstMessageLock:
    """The held lock. `release` is safe to call more than once."""

    def __init__(self, conn: AsyncConnection, key: int) -> None:
        self._conn: AsyncConnection | None = conn
        self._key = key

    async def release(self) -> None:
        """Let the lock go. Shielded from cancellation: when the client goes away mid-run, the
        server cancels the stream, and an unshielded unlock or close would be cancelled too and
        leave the lock on a pooled connection. The connection is always invalidated, never
        returned to the shared pool: closing its socket makes Postgres drop the lock even if the
        unlock did not run."""
        conn, self._conn = self._conn, None
        if conn is None:
            return
        with anyio.CancelScope(shield=True):
            try:
                with anyio.fail_after(UNLOCK_SECONDS):
                    await conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": self._key})
            except BaseException as exc:
                log.warning("first_message_unlock_failed", error=type(exc).__name__)
            finally:
                # Closing the socket drops the lock, so this runs even when the unlock timed out.
                await _drop(conn)


async def take_first_message_lock(engine: AsyncEngine, client_message_id: str) -> FirstMessageLock:
    """Take the lock, waiting up to `LOCK_WAIT_SECONDS`, or raise RunInProgress."""
    key = lock_key(client_message_id)
    conn = await engine.connect()
    try:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            got = await conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": key})
            if got:
                return FirstMessageLock(conn, key)
            if time.monotonic() >= deadline:
                raise RunInProgress(client_message_id)
            await asyncio.sleep(POLL_SECONDS)
    except BaseException:
        # `_drop` never raises, so the original RunInProgress or cancellation goes on unchanged.
        with anyio.CancelScope(shield=True):
            await _drop(conn)
        raise
