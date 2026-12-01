"""Link each Layover reply to the traveller message it answers (build step 2, #155, Codex round 1)

Adds `trip_messages.reply_to_client_message_id`, unique per trip, so a reply is found by the
traveller message's ID rather than by its position. Existing rows keep NULL there: a reply saved
before this has no link, so a resend of its traveller message runs again once (as before).
Downgrading drops the column and its constraint, and keeps the messages.

Revision ID: 186a21c3c5ed
Revises: 7dbf93c86567
Create Date: 2026-12-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "186a21c3c5ed"
down_revision: str | Sequence[str] | None = "7dbf93c86567"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "trip_messages",
        sa.Column("reply_to_client_message_id", sa.String(length=200), nullable=True),
    )
    op.create_unique_constraint(
        "uq_trip_messages_reply_to", "trip_messages", ["trip_id", "reply_to_client_message_id"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_trip_messages_reply_to", "trip_messages", type_="unique")
    op.drop_column("trip_messages", "reply_to_client_message_id")
