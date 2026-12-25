"""Stored travel guides (build step 3, #436)

Three new tables: `guides` (one revision for each place), `guide_passages` (its passages, with the
column PostgreSQL's text search reads) and `guide_retries` (when a guide may next be asked for).
Existing tables are not touched. Downgrading drops them:
each guide is fetched again when next needed.

Revision ID: e4a7c9d1b3f5
Revises: c8f5d2e0a3b7
Create Date: 2026-12-25
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e4a7c9d1b3f5"
down_revision: str | Sequence[str] | None = "c8f5d2e0a3b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "guides",
        sa.Column("place_id", sa.String(length=32), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.Column("revised_on", sa.Date(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("place_id", name=op.f("pk_guides")),
    )
    op.create_table(
        "guide_passages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("place_id", sa.String(length=32), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("section", sa.Text(), nullable=False),
        sa.Column("heading", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('english'::regconfig, section || ' ' || heading), 'A') || "
                "setweight(to_tsvector('english'::regconfig, text), 'B')",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["place_id"],
            ["guides.place_id"],
            name=op.f("fk_guide_passages_place_id_guides"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_guide_passages")),
        sa.UniqueConstraint("place_id", "position", name="uq_guide_passages_place_id"),
    )

    op.create_table(
        "guide_retries",
        sa.Column("place_id", sa.String(length=32), nullable=False),
        sa.Column("not_before", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failed", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("place_id", name=op.f("pk_guide_retries")),
    )


def downgrade() -> None:
    op.drop_table("guide_retries")
    op.drop_table("guide_passages")
    op.drop_table("guides")
