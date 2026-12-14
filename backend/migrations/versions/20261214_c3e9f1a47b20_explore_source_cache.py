"""Explore's cache and daily call counter (#326, P6a)

Two new tables, so no existing rows are affected. `source_cache` keeps an outside source's answer
for one place for 24 hours; `source_call_day` counts a source's uncached calls per day for the
daily cap. Downgrading drops both (a cache loses nothing that cannot be fetched again).

Revision ID: c3e9f1a47b20
Revises: a4c81e5d2b97
Create Date: 2026-12-14
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3e9f1a47b20"
down_revision: str | Sequence[str] | None = "a4c81e5d2b97"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_cache",
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("key", sa.String(length=200), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("source", "key", name=op.f("pk_source_cache")),
    )
    op.create_table(
        "source_call_day",
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("calls", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("source", "day", name=op.f("pk_source_call_day")),
    )


def downgrade() -> None:
    op.drop_table("source_call_day")
    op.drop_table("source_cache")
