"""The one table of what each widget kind is to Layover (`app.widget_roles`)."""

from __future__ import annotations

from typing import Any, get_args

import pytest

from app.contract.widgets import WIDGET_KINDS, Widget
from app.widget_roles import ROLES


def _union_kinds() -> set[str]:
    models = get_args(get_args(Widget)[0])
    return {kind for model in models for kind in get_args(model.model_fields["kind"].annotation)}


def test_every_kind_of_the_widget_union_has_a_row() -> None:
    """A new widget kind fails here until someone says what it is."""
    assert _union_kinds() == set(ROLES) == set(WIDGET_KINDS)


@pytest.mark.parametrize("role", ["with_an_answer_only", "pinnable", "answers_in_evals"])
def test_every_row_says_every_role(role: str) -> None:
    rules: list[Any] = [getattr(row, role) for row in ROLES.values()]
    assert all(isinstance(rule, bool) or callable(rule) for rule in rules)
