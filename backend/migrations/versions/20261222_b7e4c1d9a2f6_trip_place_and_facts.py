"""A trip's place and its facts (build step 3, #429)

New nullable columns on `trips` and `trip_pins`, `trips.declined_places` with a default of an
empty list, and the new table `trip_facts`, so existing rows stay as they are. Downgrading drops
them all: the places trips were about and their saved facts are lost, and the chat stays.

Revision ID: b7e4c1d9a2f6
Revises: d5a2b7c9e1f3
Create Date: 2026-12-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b7e4c1d9a2f6"
down_revision: str | Sequence[str] | None = "d5a2b7c9e1f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("place", postgresql.JSONB(none_as_null=True), nullable=True))
    op.add_column(
        "trips",
        sa.Column(
            "declined_places",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column("trips", sa.Column("open_question", sa.String(length=16), nullable=True))
    op.create_check_constraint(op.f("ck_trips_open_question"), "trips", "open_question = 'place'")
    op.add_column("trip_pins", sa.Column("place_id", sa.String(length=32), nullable=True))
    op.add_column("trip_pins", sa.Column("place_name", sa.Text(), nullable=True))
    op.create_table(
        "trip_facts",
        sa.Column("trip_id", sa.String(length=64), nullable=False),
        sa.Column("place_id", sa.String(length=32), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("params", sa.Text(), nullable=False),
        sa.Column("widget", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"], ["trips.id"], name=op.f("fk_trip_facts_trip_id_trips"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("trip_id", "place_id", "kind", name=op.f("pk_trip_facts")),
    )


def downgrade() -> None:
    op.drop_table("trip_facts")
    op.drop_column("trip_pins", "place_name")
    op.drop_column("trip_pins", "place_id")
    op.drop_constraint(op.f("ck_trips_open_question"), "trips", type_="check")
    op.drop_column("trips", "open_question")
    op.drop_column("trips", "declined_places")
    op.drop_column("trips", "place")
