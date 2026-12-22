"""Export the contract as JSON Schema files in the repository's `schemas/` folder.

    python -m app.contract.export            # write the files
    python -m app.contract.export --check    # exit 1, naming the files that differ or are missing

The website and other clients read these files, so they must always match the models.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, get_args

from pydantic import BaseModel, TypeAdapter

from app.contract.chat import ChatEvent, ChatInput
from app.contract.dining import DiningResult
from app.contract.explore import EventsResult, ExploreResult, PlaceChoices, SightsResult
from app.contract.facts import FactEvent, FactsRequest
from app.contract.trip import Trip
from app.contract.widgets import WIDGET_KINDS, Widget


def default_out_dir() -> Path:
    """The repository's `schemas/` folder, found from this file, not the working directory."""
    return Path(__file__).resolve().parents[4] / "schemas"


def _widget_models() -> dict[str, type[BaseModel]]:
    union = get_args(Widget)[0]
    models = {
        get_args(model.model_fields["kind"].annotation)[0]: model for model in get_args(union)
    }
    if set(models) != set(WIDGET_KINDS):
        raise RuntimeError("the Widget union and WIDGET_KINDS disagree")
    return models


def _render(schema: dict[str, Any]) -> str:
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def expected_files() -> dict[str, str]:
    """Every exported file: its path under the output folder, and its exact text."""
    files = {"trip.schema.json": _render(Trip.model_json_schema())}
    models = _widget_models()
    for kind in WIDGET_KINDS:
        files[f"widgets/{kind}.schema.json"] = _render(models[kind].model_json_schema())
    files["chat/chat-input.schema.json"] = _render(ChatInput.model_json_schema(by_alias=True))
    files["chat/chat-event.schema.json"] = _render(
        TypeAdapter(ChatEvent).json_schema(by_alias=True)
    )
    files["facts/facts-request.schema.json"] = _render(FactsRequest.model_json_schema())
    files["facts/fact-event.schema.json"] = _render(TypeAdapter(FactEvent).json_schema())
    # Source-level contracts: adapter outputs outside the Widget union (#304).
    files["sources/dining.schema.json"] = _render(DiningResult.model_json_schema())
    files["sources/sights.schema.json"] = _render(SightsResult.model_json_schema())
    files["sources/events.schema.json"] = _render(EventsResult.model_json_schema())
    files["explore.schema.json"] = _render(ExploreResult.model_json_schema())
    files["explore-choices.schema.json"] = _render(PlaceChoices.model_json_schema())
    return files


def _leftovers(out: Path, files: dict[str, str]) -> list[str]:
    """Schema files in the output folder that no model produces. `samples/` is never looked at."""
    found = [
        *out.glob("*.schema.json"),
        *out.glob("widgets/*.schema.json"),
        *out.glob("chat/*.schema.json"),
        *out.glob("facts/*.schema.json"),
        *out.glob("sources/*.schema.json"),
    ]
    return sorted(name for path in found if (name := path.relative_to(out).as_posix()) not in files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    parser.add_argument("--out", type=Path, default=default_out_dir(), help="output folder")
    args = parser.parse_args(argv)

    files = expected_files()
    if args.check:
        stale = [
            name
            for name, text in files.items()
            if not (args.out / name).is_file()
            or (args.out / name).read_text(encoding="utf-8") != text
        ]
        stale += _leftovers(args.out, files)
        for name in stale:
            print(name)
        if stale:
            print("Run `make export-schemas` and commit the result.", file=sys.stderr)
        return 1 if stale else 0

    for name, text in files.items():
        path = args.out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {len(files)} files to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
