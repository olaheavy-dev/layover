"""The brief's next step, in code with no model (build plan 2, Task 10; BRIEF-01 to BRIEF-04).

Departures are read from backend/src/app/data/uk_airports.json through `find_departure`, never
typed here: "Manchester" has one airport, "London" is a Wikidata P931 group.
"""

from __future__ import annotations

from dataclasses import replace

from app.brief.budget import OtherCurrency, Unclear, parse_budget
from app.brief.state import (
    BriefState,
    Extracted,
    is_confirmation,
    match_choice,
    next_step,
)
from app.contract.common import MoneyValue
from app.tools.airports import Choose, Found, find_departure

MAN = find_departure("Manchester")
LONDON = find_departure("London")
assert isinstance(MAN, Found)
assert isinstance(LONDON, Choose)


def full() -> BriefState:
    assert isinstance(MAN, Found)
    return BriefState(
        origin=MAN.departure,
        when="May 2027",
        nights=5,
        adults=2,
        budget=MoneyValue(amount_minor=80_000, currency="GBP"),
        feel="warm and relaxed",
    )


def test_an_empty_brief_asks_for_the_departure_first() -> None:
    step = next_step(BriefState(), Extracted())
    assert (step.action, step.ask) == ("ask", "origin")


def test_a_missing_field_is_asked_for() -> None:
    step = next_step(replace(full(), nights=None), Extracted())
    assert (step.action, step.ask) == ("ask", "nights")
    assert step.state.brief_state == "editing"


def test_all_fields_set_shows_the_summary_waiting() -> None:
    """BRIEF-01 (part): every field set, so the summary waits for the traveller to confirm."""
    step = next_step(replace(full(), feel=None), Extracted(feel="warm and relaxed"))
    assert step.action == "summary"
    assert step.state.brief_state == "waiting"
    assert step.state.summary().brief_state == "waiting"


def test_a_correction_after_the_summary_updates_and_shows_it_again() -> None:
    """BRIEF-02: the corrected budget replaces the misread one before anything is searched."""
    waiting = replace(full(), brief_state="waiting")
    step = next_step(waiting, Extracted(budget=parse_budget("£900")))
    assert step.action == "summary"
    assert step.state.budget == MoneyValue(amount_minor=90_000, currency="GBP")
    assert step.state.brief_state == "waiting"


def test_confirm_after_the_summary_confirms() -> None:
    """BRIEF-01: confirmed only after the summary, by the traveller."""
    waiting = replace(full(), brief_state="waiting")
    step = next_step(waiting, Extracted(confirms=True))
    assert step.action == "confirmed"
    assert step.state.brief_state == "confirmed"


def test_confirm_before_the_summary_does_not_confirm() -> None:
    step = next_step(replace(full(), feel=None), Extracted(confirms=True))
    assert step.action == "ask"
    assert step.state.brief_state == "editing"


def test_a_confirm_with_a_change_shows_the_summary_again() -> None:
    waiting = replace(full(), brief_state="waiting")
    step = next_step(waiting, Extracted(nights=7, confirms=True))
    assert step.action == "summary"
    assert step.state.nights == 7


def test_a_city_with_several_airports_offers_the_choices() -> None:
    """BRIEF-03: London is a group, so the group comes first, then each airport."""
    assert isinstance(LONDON, Choose)
    step = next_step(BriefState(), Extracted(origin=LONDON))
    assert step.action == "choose"
    assert step.options == tuple(LONDON.options)
    assert step.options[0].kind == "city_group"
    assert step.state.origin is None
    assert step.state.pending_choices == step.options


def test_a_typed_answer_that_matches_an_option_counts_as_the_pick() -> None:
    """BRIEF-04: "Gatwick", "LGW", the option's label and "any" each pick an option."""
    assert isinstance(LONDON, Choose)
    options = tuple(LONDON.options)
    lgw = next(o for o in options if o.codes == ["LGW"])
    assert match_choice("Gatwick", options) == lgw
    assert match_choice("lgw", options) == lgw
    assert match_choice(lgw.label, options) == lgw
    assert match_choice("any", options) == options[0]
    assert match_choice("Any London airport", options) == options[0]
    assert match_choice("Manchester", options) is None
    assert match_choice("something else", options) is None
    # Review finding: a sentence that starts with "any" is no pick of the group.
    assert match_choice("any idea about the weather?", options) is None
    assert match_choice("any cheaper from Bristol", options) is None


def test_a_pick_sets_the_departure_and_clears_the_choice() -> None:
    assert isinstance(LONDON, Choose)
    pending = BriefState(pending_choices=tuple(LONDON.options))
    pick = LONDON.options[1]
    step = next_step(pending, Extracted(origin=Found(pick)))
    assert step.state.origin == pick
    assert step.state.pending_choices == ()
    assert (step.action, step.ask) == ("ask", "when")


def test_a_non_uk_airport_is_asked_again() -> None:
    step = next_step(BriefState(), Extracted(origin=find_departure("Paris")))
    assert (step.action, step.ask, step.problem) == ("ask", "origin", "not_uk")


def test_gibberish_is_asked_again() -> None:
    step = next_step(BriefState(), Extracted(origin=find_departure("xqzv blorp")))
    assert step.problem == "no_match"


def test_more_than_eight_matches_asks_to_narrow() -> None:
    many = Choose([MAN.departure] * 9)  # type: ignore[union-attr]
    step = next_step(BriefState(), Extracted(origin=many))
    assert (step.ask, step.problem) == ("origin", "too_many")


def test_another_currency_is_asked_again_never_converted() -> None:
    step = next_step(replace(full(), budget=None), Extracted(budget=OtherCurrency("EUR")))
    assert (step.ask, step.problem) == ("budget", "other_currency")
    assert step.state.budget is None


def test_an_unclear_budget_is_asked_again() -> None:
    step = next_step(replace(full(), budget=None), Extracted(budget=Unclear("800")))
    assert step.problem == "unclear_budget"


def test_children_are_kept_but_never_assumed() -> None:
    assert full().summary().children is None
    step = next_step(full(), Extracted(children=1))
    assert step.state.children == 1


def test_impossible_numbers_are_not_kept() -> None:
    step = next_step(replace(full(), nights=None), Extracted(nights=0, adults=0))
    assert step.state.nights is None
    assert step.state.adults == 2


def test_the_confirm_button_text_counts_as_a_confirmation() -> None:
    assert is_confirmation("Confirm")
    assert is_confirmation(" yes ")
    assert not is_confirmation("yes but 7 nights")


def test_a_stored_brief_round_trips() -> None:
    state = replace(full(), brief_state="waiting")
    summary = state.summary()
    assert BriefState.from_stored(summary, state.origin) == state


def test_a_departure_correction_to_a_group_drops_the_old_airport() -> None:
    """Codex round 1 (comment 4754754064), BRIEF-02 and BRIEF-03: "from London, actually" after a
    Manchester summary offers London's choices and keeps no departure until one is picked."""
    assert isinstance(LONDON, Choose)
    waiting = replace(full(), brief_state="waiting")
    step = next_step(waiting, Extracted(origin=LONDON))
    assert step.action == "choose"
    assert step.state.origin is None
    assert step.state.pending_choices == tuple(LONDON.options)


def test_an_unresolved_choice_survives_an_answer_to_another_field() -> None:
    """Codex round 1: a later "seven nights too" keeps the London choice open; the summary never
    comes back with Manchester, so it can't be confirmed."""
    assert isinstance(LONDON, Choose)
    choosing = next_step(replace(full(), brief_state="waiting"), Extracted(origin=LONDON)).state
    step = next_step(choosing, Extracted(nights=7))
    assert step.action == "choose"
    assert step.options == tuple(LONDON.options)
    assert step.state.origin is None
    assert step.state.nights == 7
    confirm = next_step(step.state, Extracted(confirms=True))
    assert confirm.action == "choose"
    assert confirm.state.brief_state != "confirmed"


def test_a_failed_departure_correction_does_not_keep_the_old_airport() -> None:
    """Codex round 1: "from Paris, actually" asks again and keeps no Manchester to fall back on."""
    step = next_step(
        replace(full(), brief_state="waiting"), Extracted(origin=find_departure("Paris"))
    )
    assert (step.action, step.ask, step.problem) == ("ask", "origin", "not_uk")
    assert step.state.origin is None


def test_a_budget_problem_with_an_open_choice_is_said_and_asked_again() -> None:
    """Review of Codex round 1: "From London, budget €3000" after a £800 brief offers the choice,
    says why the budget can't be used, and keeps no old budget to fall back on."""
    assert isinstance(LONDON, Choose)
    step = next_step(
        replace(full(), brief_state="waiting"),
        Extracted(origin=LONDON, budget=OtherCurrency("EUR")),
    )
    assert step.action == "choose"
    assert step.problem == "other_currency"
    assert step.state.budget is None
    pick = next_step(step.state, Extracted(origin=Found(LONDON.options[1])))
    assert (pick.action, pick.ask) == ("ask", "budget")
