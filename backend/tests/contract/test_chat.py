"""Tests for the chat contract: the request body and the AG-UI events the stream carries.

Expected failure before the models exist: `app.contract.chat` cannot be imported.
Field names and `type` strings follow `@ag-ui/core` 1.0.5 (camelCase on the wire).
"""

import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    ChatInput,
    ReplySaved,
    ReplySavedValue,
    RunError,
    RunFinished,
    RunStarted,
    SubagentFinished,
    SubagentStarted,
    TextMessageContent,
    TextMessageEnd,
    TextMessageStart,
    TripCreated,
    TripCreatedValue,
)
from app.contract.samples import SamplesUnavailable, load_sample_chat, sample_chat_names
from app.contract.widgets import Choices, NotKnown
from app.settings import DEFAULT_SAMPLES_DIR

_EVENT: TypeAdapter[ChatEvent] = TypeAdapter(ChatEvent)

_NOT_KNOWN = {
    "kind": "not_known",
    "state": "not_known",
    "missing": "Local bus fares in Lisbon",
    "sources": [],
}


def test_snapshot_kind_must_match_widget() -> None:
    with pytest.raises(ValidationError, match="activity_type"):
        _EVENT.validate_python(
            {
                "type": "ACTIVITY_SNAPSHOT",
                "messageId": "m1",
                "activityType": "money",
                "content": _NOT_KNOWN,
            }
        )


def test_empty_delta_rejected() -> None:
    with pytest.raises(ValidationError):
        TextMessageContent(message_id="m1", delta="")


def test_choices_snapshot_validates() -> None:
    event = _EVENT.validate_python(
        {
            "type": "ACTIVITY_SNAPSHOT",
            "messageId": "m1",
            "activityType": "choices",
            "content": {
                "kind": "choices",
                "state": "filled",
                "question": "Which airport would you fly from?",
                "options": [
                    {"label": "London Heathrow (LHR)", "value": "LHR"},
                    {"label": "London Gatwick (LGW)", "value": "LGW"},
                ],
                "sources": [
                    {"status": "cached", "source": "OurAirports", "data_date": "2026-11-18"}
                ],
            },
        }
    )
    assert isinstance(event, ActivitySnapshot)
    assert isinstance(event.content, Choices)


def test_unknown_activity_type_rejected() -> None:
    with pytest.raises(ValidationError):
        _EVENT.validate_python(
            {
                "type": "ACTIVITY_SNAPSHOT",
                "messageId": "m1",
                "activityType": "banana",
                "content": _NOT_KNOWN,
            }
        )


def test_message_too_long_rejected() -> None:
    def body(length: int) -> dict[str, object]:
        return {"runId": "r1", "message": {"id": "u1", "content": "x" * length}}

    with pytest.raises(ValidationError):
        ChatInput.model_validate(body(4001))
    assert ChatInput.model_validate(body(4000)).message.content == "x" * 4000


def test_empty_message_rejected() -> None:
    with pytest.raises(ValidationError):
        ChatInput.model_validate({"runId": "r1", "message": {"id": "u1", "content": ""}})


def test_chat_input_thread_id_is_optional_and_camel_case() -> None:
    first = ChatInput.model_validate({"runId": "r1", "message": {"id": "u1", "content": "Hi"}})
    assert first.thread_id is None
    again = ChatInput.model_validate(
        {"threadId": "a" * 22, "runId": "r2", "message": {"id": "u2", "content": "Hi"}}
    )
    assert again.thread_id == "a" * 22
    with pytest.raises(ValidationError):  # a thread is a trip ID: 22 URL-safe characters
        ChatInput.model_validate(
            {"threadId": "t1", "runId": "r2", "message": {"id": "u2", "content": "Hi"}}
        )
    with pytest.raises(ValidationError):  # extra fields are refused
        ChatInput.model_validate(
            {"runId": "r1", "message": {"id": "u1", "content": "Hi"}, "extra": 1}
        )


def test_events_use_camel_case_on_the_wire() -> None:
    started = RunStarted(thread_id="t1", run_id="r1").model_dump(by_alias=True)
    assert started == {"type": "RUN_STARTED", "threadId": "t1", "runId": "r1"}
    snapshot = ActivitySnapshot(
        message_id="m1", activity_type="not_known", content=NotKnown.model_validate(_NOT_KNOWN)
    ).model_dump(by_alias=True, exclude_none=True)
    assert snapshot["type"] == "ACTIVITY_SNAPSHOT"
    assert snapshot["messageId"] == "m1"
    assert snapshot["activityType"] == "not_known"
    sub = SubagentStarted(
        subagent_run_id="s1", name="fares", description="Checks fares"
    ).model_dump(by_alias=True)
    assert sub == {
        "type": "SUBAGENT_STARTED",
        "subagentRunId": "s1",
        "name": "fares",
        "description": "Checks fares",
    }


def test_unset_optional_fields_are_left_out_not_null() -> None:
    required_only = [
        RunStarted(thread_id="t", run_id="r"),
        RunFinished(thread_id="t", run_id="r"),
        RunError(message="No"),
        TextMessageStart(message_id="m"),
        TextMessageContent(message_id="m", delta="a"),
        TextMessageEnd(message_id="m"),
        SubagentStarted(subagent_run_id="s", name="n"),
        SubagentFinished(subagent_run_id="s"),
        ActivitySnapshot(
            message_id="m", activity_type="not_known", content=NotKnown.model_validate(_NOT_KNOWN)
        ),
    ]
    for event in required_only:
        wire = event.model_dump(by_alias=True)
        assert None not in wire.values()
        assert json.loads(event.model_dump_json(by_alias=True)).keys() >= {"type"}
    assert "null" not in RunError(message="No").model_dump_json(by_alias=True)
    assert ChatInput.model_validate(
        {"runId": "r", "message": {"id": "u", "content": "Hi"}}
    ).model_dump(by_alias=True) == {"runId": "r", "message": {"id": "u", "content": "Hi"}}


def test_exported_schema_requires_type_and_has_no_null() -> None:
    schema = TypeAdapter(ChatEvent).json_schema(by_alias=True)
    assert "null" not in json.dumps(schema["$defs"]["RunError"]["properties"]["code"])
    assert "type" in schema["$defs"]["TextMessageEnd"]["required"]
    assert "type" in schema["$defs"]["RunError"]["required"]
    assert "null" not in json.dumps(schema["$defs"]["SubagentStarted"]["properties"])


def test_event_type_strings_are_the_ag_ui_ones() -> None:
    samples = [
        load_sample_chat(DEFAULT_SAMPLES_DIR, n) for n in sample_chat_names(DEFAULT_SAMPLES_DIR)
    ]
    used = {e.type for events in samples for e in events}
    assert used <= {
        "RUN_STARTED",
        "RUN_FINISHED",
        "RUN_ERROR",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "ACTIVITY_SNAPSHOT",
        "SUBAGENT_STARTED",
        "SUBAGENT_FINISHED",
        "CUSTOM",
    }


def test_trip_created_is_an_ag_ui_custom_event() -> None:
    """Plan Task 11: AG-UI's CUSTOM event, named trip_created, with the trip's ID."""
    event = TripCreated(name="trip_created", value=TripCreatedValue(trip_id="A" * 22))
    assert event.model_dump(by_alias=True) == {
        "type": "CUSTOM",
        "name": "trip_created",
        "value": {"tripId": "A" * 22},
    }
    with pytest.raises(ValidationError):
        TripCreatedValue(trip_id="../admin")


def test_new_trip_samples_announce_the_trip_and_the_decline_does_not() -> None:
    for name in ("brief-first-message", "clarifying", "departure-choices", "new-trip-run-error"):
        events = load_sample_chat(DEFAULT_SAMPLES_DIR, name)
        [created] = [e for e in events if isinstance(e, TripCreated)]
        started = events[0]
        assert isinstance(started, RunStarted)
        assert created.value.trip_id == started.thread_id, name
    declined = load_sample_chat(DEFAULT_SAMPLES_DIR, "declined")
    assert not [e for e in declined if isinstance(e, TripCreated)]


def test_every_chat_sample_validates() -> None:
    names = sample_chat_names(DEFAULT_SAMPLES_DIR)
    assert names == sorted(
        [
            "brief-confirmed",
            "brief-first-message",
            "clarifying",
            "declined",
            "departure-choices",
            "new-trip-run-error",
            "not-known-facts",
            "run-error",
            "web-results",
            "web-search-error",
        ]
    )
    for name in names:
        events = load_sample_chat(DEFAULT_SAMPLES_DIR, name)
        assert isinstance(events[0], RunStarted), name
        # A run ends with RUN_FINISHED, or with RUN_ERROR (and nothing after it).
        assert events[-1].type in {"RUN_FINISHED", "RUN_ERROR"}, name
        for event in events:
            assert _EVENT.validate_python(event.model_dump(by_alias=True)) == event


def test_text_messages_open_stream_and_close_in_order() -> None:
    for name in sample_chat_names(DEFAULT_SAMPLES_DIR):
        open_ids: set[str] = set()
        for event in load_sample_chat(DEFAULT_SAMPLES_DIR, name):
            if event.type == "TEXT_MESSAGE_START":
                open_ids.add(event.message_id)
            elif event.type == "TEXT_MESSAGE_CONTENT":
                assert event.message_id in open_ids, name
            elif event.type == "TEXT_MESSAGE_END":
                open_ids.remove(event.message_id)
        assert not open_ids, f"{name}: a text message is never closed"


def test_samples_send_text_before_widgets() -> None:
    """A reply's text comes before its widgets (#182): a reload draws the saved text first, so a
    live run that sent a widget first read differently after a refresh."""
    checked = 0
    for name in sample_chat_names(DEFAULT_SAMPLES_DIR):
        events = load_sample_chat(DEFAULT_SAMPLES_DIR, name)
        text_ends = [i for i, e in enumerate(events) if isinstance(e, TextMessageEnd)]
        snapshots = [i for i, e in enumerate(events) if isinstance(e, ActivitySnapshot)]
        if text_ends and snapshots:
            assert max(text_ends) < min(snapshots), f"{name}: a widget comes before the text"
            checked += 1
    # Never passes by checking nothing: brief-confirmed and web-results each have text and a widget.
    assert checked >= 2


def test_chat_samples_are_marked_as_samples(tmp_path: Path) -> None:
    (tmp_path / "chat").mkdir()
    (tmp_path / "chat" / "bad.json").write_text('{"events": []}')
    with pytest.raises(ValidationError):
        load_sample_chat(tmp_path, "bad")


def test_missing_chat_samples_are_reported(tmp_path: Path) -> None:
    with pytest.raises(SamplesUnavailable):
        sample_chat_names(tmp_path)
    with pytest.raises(SamplesUnavailable):
        load_sample_chat(tmp_path, "nope")


def test_message_with_a_nul_character_rejected() -> None:
    """PostgreSQL text cannot hold NUL (0x00): the insert would fail, so the contract refuses it
    first. Every other character, new lines and emoji included, is allowed."""
    body = {"runId": "r1", "message": {"id": "u1", "content": "Lisbon\x00in May"}}
    with pytest.raises(ValidationError):
        ChatInput.model_validate(body)
    ok = {"runId": "r1", "message": {"id": "u1", "content": "Lisbon\nin May \U0001f600"}}
    assert ChatInput.model_validate(ok).message.content == "Lisbon\nin May \U0001f600"


def test_reply_saved_is_an_ag_ui_custom_event_with_the_saved_position() -> None:
    """3c: AG-UI's CUSTOM event, named reply_saved, with the saved reply's position."""
    event = ReplySaved(name="reply_saved", value=ReplySavedValue(message_seq=4))
    assert event.model_dump(by_alias=True) == {
        "type": "CUSTOM",
        "name": "reply_saved",
        "value": {"messageSeq": 4},
    }
    for bad in (0, -1):
        with pytest.raises(ValidationError):
            ReplySavedValue(message_seq=bad)


def test_the_two_custom_events_are_told_apart_by_name() -> None:
    parsed = TypeAdapter(ChatEvent).validate_python
    assert isinstance(
        parsed({"type": "CUSTOM", "name": "reply_saved", "value": {"messageSeq": 2}}), ReplySaved
    )
    assert isinstance(
        parsed({"type": "CUSTOM", "name": "trip_created", "value": {"tripId": "A" * 22}}),
        TripCreated,
    )
    with pytest.raises(ValidationError):
        parsed({"type": "CUSTOM", "name": "something_else", "value": {}})
