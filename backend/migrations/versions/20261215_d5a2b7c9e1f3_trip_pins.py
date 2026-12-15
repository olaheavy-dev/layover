"""Pinned side answers (batch G, 3c)

A new table, so no existing rows are affected. `trip_pins` holds where a pinned widget is stored
(the trip, the message's position and the widget's index), never a copy of it. Downgrading drops
it, which loses the pins (the chat messages they point at stay).

Revision ID: d5a2b7c9e1f3
Revises: c3e9f1a47b20
Create Date: 2026-12-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d5a2b7c9e1f3"
down_revision: str | Sequence[str] | None = "c3e9f1a47b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trip_pins",
        sa.Column("trip_id", sa.String(length=64), nullable=False),
        sa.Column("message_seq", sa.Integer(), nullable=False),
        sa.Column("widget_index", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column(
            "pinned_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"], ["trips.id"], name=op.f("fk_trip_pins_trip_id_trips"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint(
            "trip_id", "message_seq", "widget_index", name=op.f("pk_trip_pins")
        ),
    )


def downgrade() -> None:
    op.drop_table("trip_pins")
