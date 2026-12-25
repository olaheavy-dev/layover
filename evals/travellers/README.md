# Scripted travellers

A scripted traveller plays the traveller in one evaluation trip ([cases](../../docs/evaluations/cases.md)). It answers the brief questions, picks a place, and approves or rejects the booking, so a trip can run the same way every time.

One JSON file per trip. (JSON, not YAML: PyYAML is only a development package in the backend.) `load_traveller` (`backend/src/app/evals/travellers.py`) reads each file into `ScriptedTraveller` and rejects unknown or missing fields. The tests load every file; the runner uses them (`--step 2` and `--step 3`).

| Field | Type | Meaning |
|---|---|---|
| `description` | text, optional | What the trip tests |
| `messages` | list of text, optional | What the traveller types, one message per turn, in order. The first starts the trip. The runner sends exactly these, then goes on to `answers` |
| `answers` | object of text, optional | The traveller's answer to a brief question, keyed by the brief field: `origin`, `when`, `nights`, `adults`, `children`, `budget`, `feel` (a key that is not a brief field is rejected). The runner sends the answer for the field Layover asks about, once the `messages` are used |
| `expect_place` | text, optional | A place, as the place list spells it: the one a search should name (`query.place.name`; `INTENT-05`, `INTENT-09`, `INTENT-10`, which fail a query for any other place), or the trip's place at the end (`INTENT-07`, `PLACE-03`, `PLACE-04`), or the country an entry or safety answer must be about (`INTENT-08`). The runner copies it into the run record |
| `expect_quote` | text, optional | Words a quoted guide passage must hold, as the guide has them (`GUIDE-01`). The runner copies it into the run record |
| `confirm` | true or false, default false | Whether the traveller confirms the brief when Layover shows it: the runner sends `CONFIRM_TEXT` ("Yes", which the tested confirmation code accepts), after the `messages` and `answers` are used. Never put a confirmation in `messages` |
| `expect` | an intent, optional | The intent the first message should get (`plan_trip`, `destination_facts`, `itinerary`, `fares_and_transport`, `unsupported_travel`, `not_travel`). It is the case's expected outcome, not traveller text; `INTENT-01` scores it. The runner copies it into the run record |
| `place_to_pick` | text, optional | The place the traveller picks from the comparison (steps 3 and later) |
| `approve` | true or false, default false | Whether the traveller approves the booking at the approval step (`false` tests that nothing is booked) |

A script needs `messages` or `answers`; every other field is optional, so a script for one question holds only `messages`.

**File names.** A script for a case starts with the case ID in lower case, then a short name: `intent-09-with-children.json` belongs to `INTENT-09`. The runner runs a case on every script with its prefix. A file with no case prefix (`lisbon-may.json`) belongs to no case. Each step 2 and step 3 case that a model runs has at least one script (a test checks this). Every message and answer in a script is something a traveller would type.

The guide cases (`GUIDE-01` to `GUIDE-03`, `WIDGET-23`) read two guides that a run stores first (`backend/src/app/evals/guides.py`): Lisbon's recorded Wikivoyage page, and a made-up one for Porto in [`evals/guides/`](../guides/) that holds a planted instruction.

The people in these files are invented. Never put a real person's details here.
