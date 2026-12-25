"""Vectors for guide passages (build step 3, #437)

A nullable column, filled only with `GUIDE_VECTORS` on. No index: a search compares the passages
of one place, a few hundred at most. It depends on revision 0001 (the template's branch), which
enables the `vector` extension: on a database that lacks it, that revision fails with PostgreSQL's
own message that the extension is not available. Downgrading drops the column: the vectors are
made again when the switch is on.

Revision ID: f1b8d4a6c2e9
Revises: e4a7c9d1b3f5
Create Date: 2026-12-25
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR

revision: str = "f1b8d4a6c2e9"
down_revision: str | Sequence[str] | None = "e4a7c9d1b3f5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = "0001"


def upgrade() -> None:
    op.add_column("guide_passages", sa.Column("embedding", VECTOR(384), nullable=True))


def downgrade() -> None:
    op.drop_column("guide_passages", "embedding")
