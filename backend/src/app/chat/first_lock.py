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
leaves no query hanging. If the unlock fails, the connection is invalidated, which closes it and so
drops the lock.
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
                # Closing the socket drops the lock, so these run even when the unlock timed out.
                for step in (conn.invalidate, conn.close):
                    # Each step on its own, so a failed invalidate never skips the close.
                    try:
                        with anyio.move_on_after(UNLOCK_SECONDS):
                            await step()
                    except Exception as exc:
                        log.warning("first_message_close_failed", error=type(exc).__name__)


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
        with anyio.CancelScope(shield=True):
            await conn.invalidate()
            await conn.close()
        raise
