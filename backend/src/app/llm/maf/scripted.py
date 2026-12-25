"""A scripted chat client: the model the chat uses outside production (CHAT_REPLIES=scripted).

It sits where the provider's client would, inside the gateway's middleware chain (redaction, then
the budget), so a scripted call goes through exactly what a real call goes through. It answers the
agents' structured outputs from `scripted_replies.json`, keyed by the agent asking ("classifier",
"brief", "research") and by the traveller's exact message. An entry may list `tool_calls`: the
first call for the message then asks for those tools, and the next one answers, so the tools run
as they would with a model. A message with no entry raises `NotScripted`, so a
missing entry fails loudly. A message with personal data never matches a script key: redaction
changes it first, and the script holds none. Scripted calls report zero usage, so the gateway
records them at $0 under the model name `scripted`.

`ScriptedBase` is the provider-level fake the backend tests also build on (tests/harness/maf.py).
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator, Awaitable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import structlog
from agent_framework import (
    BaseChatClient,
    ChatMiddlewareLayer,
    ChatResponse,
    ChatResponseUpdate,
    Content,
    FunctionInvocationLayer,
    Message,
    ResponseStream,
    UsageDetails,
)
from agent_framework.observability import ChatTelemetryLayer

from app.llm.core.prices import Price, Rates
from app.llm.maf.gateway import Gateway, NoExtraChatMiddleware, check_chain
from app.llm.maf.middleware import current_tags

__all__ = [
    "NOT_SCRIPTED",
    "SCRIPTED_MODEL",
    "SCRIPTED_PRICE",
    "SCRIPT_PATH",
    "NotScripted",
    "ScriptedBase",
    "ScriptedChatClient",
    "install",
    "load_script",
]

log = structlog.get_logger()

SCRIPT_PATH = Path(__file__).with_name("scripted_replies.json")
# The model name the gateway records scripted calls under (E2's cost report leaves it out).
SCRIPTED_MODEL = "scripted"
# What a scripted call costs: nothing, because no provider is contacted. The gateway's meter prices
# scripted calls with this, so a call reserves 0 and keeps 0 when it fails (a missing script entry
# included), instead of keeping a reservation made at the real model's prices. `checked` and
# `source` are required by Price; there is no provider page for a price that is free by design.
SCRIPTED_PRICE = Price(
    Rates(0, 0, 0, 0, 0),
    checked="2026-12-08",
    source="https://github.com/olaheavy-dev/layover",
)

# Where the traveller's message starts in what each agent sends (app/agents/classifier.py's
# `conversation`, app/agents/brief.py's `extract` and
# app/agents/research.py's `question_message`, app/agents/guides.py's `pick_message`): the script
# is keyed by the text after it.
MARKERS: Mapping[str, str] = {
    "classifier": "Latest message from the traveller: ",
    "brief": "Traveller's latest message: ",
    "research": "Latest message from the traveller: ",
    "guide": "Latest message from the traveller: ",
}


class NotScripted(RuntimeError):
    """The script has no entry for this agent and message. Carries the agent's role, never the
    traveller's text (it stays out of logs)."""


# The error a missing entry raises, for `pytest.raises(NOT_SCRIPTED)` and `except NOT_SCRIPTED`.
NOT_SCRIPTED = NotScripted


def load_script() -> dict[str, dict[str, Any]]:
    """The script: agent role, then the traveller's exact message, giving the agent's structured
    answer as JSON."""
    data: dict[str, dict[str, Any]] = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    return data


class ScriptedBase(BaseChatClient[Any]):
    """The provider-level fake: answers (or fails) from a script, one item per call, and remembers
    the messages and options it was given. `calls` counts every call it received."""

    def __init__(self, script: Sequence[Any] = (), **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.script: list[Any] = list(script)
        self.seen: list[list[Message]] = []
        self.seen_options: list[Mapping[str, Any]] = []
        self.calls = 0

    def take(self, messages: Sequence[Message], options: Mapping[str, Any]) -> Any:
        """Record the call and return its script item (the next one by default)."""
        self.calls += 1
        self.seen.append(list(messages))
        self.seen_options.append(dict(options))
        return self.script.pop(0)

    def response_for(self, item: Any, options: Mapping[str, Any]) -> ChatResponse[Any]:
        """The item as a response; an exception is raised, as a failed provider call would."""
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, ChatResponse):
            return item
        raise TypeError(f"a scripted item must be a ChatResponse or an exception: {item!r}")

    def updates_for(self, item: Any, options: Mapping[str, Any]) -> Iterator[ChatResponseUpdate]:
        """The item as a provider streams it: the contents, then the usage."""
        response = self.response_for(item, options)
        for message in response.messages:
            yield ChatResponseUpdate(
                role="assistant", contents=list(message.contents), message_id="msg_scripted"
            )
        if response.usage_details is not None:
            yield usage_update(response.usage_details)

    def _inner_get_response(
        self,
        *,
        messages: Sequence[Message],
        stream: bool,
        options: Mapping[str, Any],
        **kwargs: Any,
    ) -> Awaitable[ChatResponse[Any]] | ResponseStream[ChatResponseUpdate, ChatResponse[Any]]:
        if stream:
            return self._stream(messages, options)

        async def answer() -> ChatResponse[Any]:
            return self.response_for(self.take(messages, options), options)

        return answer()

    def _stream(
        self, messages: Sequence[Message], options: Mapping[str, Any]
    ) -> ResponseStream[ChatResponseUpdate, ChatResponse[Any]]:
        async def updates() -> AsyncGenerator[ChatResponseUpdate]:
            for update in self.updates_for(self.take(messages, options), options):
                yield update

        response_format = options.get("response_format")

        def final(collected: Sequence[ChatResponseUpdate]) -> ChatResponse[Any]:
            return ChatResponse.from_updates(collected, output_format_type=response_format)

        return ResponseStream(updates(), finalizer=final)


def usage_update(usage: UsageDetails) -> ChatResponseUpdate:
    return ChatResponseUpdate(
        role="assistant", contents=[Content.from_usage(usage)], message_id="msg_scripted"
    )


def _traveller_text(role: str, messages: Sequence[Message]) -> str | None:
    """The traveller's message in the last user message, or None when it isn't there."""
    marker = MARKERS.get(role)
    users = [m for m in messages if m.role == "user"]
    if marker is None or not users:
        return None
    text = "".join(c.text or "" for c in users[-1].contents if c.type == "text")
    _, found, tail = text.rpartition(marker)
    return tail if found else None


class ScriptedChatClient(
    NoExtraChatMiddleware,
    FunctionInvocationLayer[Any],
    ChatMiddlewareLayer[Any],
    ChatTelemetryLayer[Any],
    ScriptedBase,
):
    """The layers of MAF's real clients, in their order, over a base that answers from the script.

    `calls` counts every model call it received (a test checks that a retry makes none) and
    `calls_by_role` counts them per agent."""

    def __init__(self, script: Mapping[str, Mapping[str, Any]], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.entries = script
        self.calls_by_role: dict[str, int] = {}

    def take(self, messages: Sequence[Message], options: Mapping[str, Any]) -> Any:
        self.calls += 1
        self.seen.append(list(messages))
        self.seen_options.append(dict(options))
        # The agent asking: its prompt's name, which the agents tag every call with.
        role = current_tags().prompt or ""
        self.calls_by_role[role] = self.calls_by_role.get(role, 0) + 1
        text = _traveller_text(role, messages)
        entry = self.entries.get(role, {}).get(text) if text is not None else None
        if entry is None:
            log.warning("chat_message_not_scripted", role=role)
            raise NotScripted(f"no scripted answer for the {role or 'unknown'} agent")
        answered = any(c.type == "function_result" for m in messages for c in m.contents)
        calls = entry.get("tool_calls", [])
        if calls and not answered and options.get("tools"):
            contents = [
                Content.from_function_call(
                    f"call_scripted_{number}",
                    call["name"],
                    arguments=json.dumps(call["arguments"]),
                )
                for number, call in enumerate(calls)
            ]
            return ChatResponse(
                messages=[Message("assistant", contents)],
                model=SCRIPTED_MODEL,
                usage_details=UsageDetails(input_token_count=0, output_token_count=0),
            )
        answer = {key: value for key, value in entry.items() if key != "tool_calls"}
        response: ChatResponse[Any] = ChatResponse(
            messages=[Message("assistant", [json.dumps(answer)])],
            model=SCRIPTED_MODEL,
            response_format=options.get("response_format"),
            usage_details=UsageDetails(input_token_count=0, output_token_count=0),
        )
        return response


def install(gateway: Gateway, script: Mapping[str, Mapping[str, Any]] | None = None) -> None:
    """Put a scripted client on the gateway, where the provider's would be, and record its calls
    under the model name `scripted`. The middleware chain is the gateway's own."""
    client = ScriptedChatClient(
        load_script() if script is None else script,
        middleware=gateway.middleware,
        function_invocation_configuration=gateway.tool_loop,
    )
    check_chain(client, gateway.middleware)
    gateway._client = client
    gateway.meter.model = SCRIPTED_MODEL
    # Only the meter's price: the gateway keeps the real model's price and window for its context
    # report. Real models keep their own price, so their unknown failures still keep a reservation.
    gateway.meter.price = SCRIPTED_PRICE
