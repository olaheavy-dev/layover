"""Calls sent to a source with limits (Open-Meteo, build step 3, #432)

A new table, `source_calls`, with one row for each card's calls, so existing rows stay as they
are. Downgrading drops it: the count of the last day's calls is lost, so the limits start again
from nothing.

Revision ID: c8f5d2e0a3b7
Revises: b7e4c1d9a2f6
Create Date: 2026-12-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8f5d2e0a3b7"
down_revision: str | Sequence[str] | None = "b7e4c1d9a2f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_calls",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cost", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_calls")),
    )
    op.create_index("ix_source_calls_source_at", "source_calls", ["source", "at"])


def downgrade() -> None:
    op.drop_index("ix_source_calls_source_at", table_name="source_calls")
    op.drop_table("source_calls")
