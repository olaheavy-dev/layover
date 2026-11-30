"""A routing graph on MAF's `WorkflowBuilder`, for product code that may not import MAF.

Only app/llm/maf may import `agent_framework` (lint-imports and tests/test_llm_maf_surface.py), so
product code describes its graph with plain async functions and this module builds the MAF
workflow: a first step whose result picks one route by key (MAF's switch-case edge group), each
route a step of its own. Every step is a MAF executor with a stable id, so MAF's run events say
which part is working.

    graph = RoutingGraph(
        start=Step("classify", classify),
        routes={"plan_trip": Step("brief", brief), ...},
        route_of=lambda result: result.route,
    )
    async for event in graph.run(message):
        ...  # GraphEvent("started" | "finished" | "output", step_id, value)

A step's own exception is raised from `run` as it is (MAF re-raises it), after the events before
it. Not checkpointed: Layover keeps the trip's state in its own tables (build plan 2, design 6a).

Layover-local, not from the template: a template candidate.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from agent_framework import Case, Default, FunctionExecutor, WorkflowBuilder, WorkflowContext

__all__ = ["GraphEvent", "RoutingGraph", "Step"]


@dataclass(frozen=True)
class Step:
    """One part of the graph: a stable id and the async function that does its work."""

    id: str
    run: Callable[[Any], Awaitable[Any]]


@dataclass(frozen=True)
class GraphEvent:
    kind: Literal["started", "finished", "output"]
    step_id: str
    value: Any = None


class RoutingGraph:
    def __init__(
        self,
        *,
        start: Step,
        routes: Mapping[str, Step],
        route_of: Callable[[Any], str],
        default: str,
    ) -> None:
        """`route_of` names the route for the start step's result; a name not in `routes` takes
        the `default` route."""
        if default not in routes:
            raise ValueError("the default route must be one of the routes")
        self._ids = {start.id, *(step.id for step in routes.values())}

        async def first(message: Any, ctx: WorkflowContext[Any]) -> None:
            await ctx.send_message(await start.run(message))

        def route(step: Step) -> Callable[..., Awaitable[None]]:
            async def handle(message: Any, ctx: WorkflowContext[None, Any]) -> None:
                await ctx.yield_output(await step.run(message))

            return handle

        start_executor = FunctionExecutor(first, id=start.id, input=object, output=object)
        executors = {
            key: FunctionExecutor(route(step), id=step.id, input=object, workflow_output=object)
            for key, step in routes.items()
        }
        cases: list[Case | Default] = [
            Case(condition=_is(route_of, key), target=executor)
            for key, executor in executors.items()
            if key != default
        ]
        cases.append(Default(target=executors[default]))
        self._workflow = (
            WorkflowBuilder(start_executor=start_executor)
            .add_switch_case_edge_group(start_executor, cases)
            .build()
        )

    async def run(self, message: Any) -> AsyncIterator[GraphEvent]:
        stream: Any = self._workflow.run(message, stream=True)
        async for event in stream:
            step_id = getattr(event, "executor_id", None)
            if step_id not in self._ids:
                continue
            if event.type == "executor_invoked":
                yield GraphEvent("started", step_id)
            elif event.type == "executor_completed":
                yield GraphEvent("finished", step_id)
            elif event.type == "output":
                yield GraphEvent("output", step_id, event.data)


def _is(route_of: Callable[[Any], str], key: str) -> Callable[[Any], bool]:
    return lambda result: route_of(result) == key
