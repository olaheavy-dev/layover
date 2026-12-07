"""An index for finding a retried first message (build step 2, PR E1, #178)

Adds a partial index on `trip_messages (client_message_id)` for first traveller messages
(`seq = 1`), the rows `find_retried_trip` looks up. Downgrading drops the index.

Revision ID: 20261207_0009
Revises: 186a21c3c5ed
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0009"
down_revision: str | Sequence[str] | None = "186a21c3c5ed"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_trip_messages_first_client_message_id",
        "trip_messages",
        ["client_message_id"],
        postgresql_where=sa.text("seq = 1"),
    )


def downgrade() -> None:
    op.drop_index("ix_trip_messages_first_client_message_id", table_name="trip_messages")
