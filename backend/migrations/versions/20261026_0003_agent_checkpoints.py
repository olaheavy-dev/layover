"""Agent checkpoints (not used here)

This project's framework (MAF) keeps no LangGraph checkpoint tables, so this
revision does nothing. It keeps its place in the chain, so a project that adds model code later
(or ran it before) follows the same history.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-26
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
