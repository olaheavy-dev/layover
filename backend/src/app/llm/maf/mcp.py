"""MAF's MCP tool on an in-process MCP server (build plan 2, Task 17; decisions 0009 and 0013).

Layover's own project file in the gateway's folder: only `app/llm/maf/` may import Agent
Framework. The caller enters an `mcp.Client` on the server and hands it to MAF as a caller-owned
client, as MAF's MCP tools page shows
(https://learn.microsoft.com/agent-framework/agents/tools/local-mcp-tools, "Choose connection
ownership", read 3 Dec 2026). The tool goes into `gateway.agent(...)` like a function, so the
agent's model calls stay redacted and budgeted.

    async with mcp_tools(server, allowed=["find_departure"]) as tool:
        agent = gateway.agent([tool, check_budget], instructions=prompt.text)
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

from agent_framework import MCPStreamableHTTPTool
from mcp.server.mcpserver import MCPServer

from mcp import Client


@asynccontextmanager
async def mcp_tools(
    server: MCPServer, *, allowed: Sequence[str]
) -> AsyncIterator[MCPStreamableHTTPTool]:
    """The server's `allowed` tools as one MAF tool, connected for the length of the block. Its
    prompts are not loaded.

    The server's tasks start when the client connects and keep the trip bound then
    (`app.tools.query_check.bind_trip`): open this inside the run's `bind_trip` block, once per
    run, and never reuse it for another trip."""
    async with (
        Client(server) as client,
        MCPStreamableHTTPTool(
            name="layover",
            mcp_client=client,
            allowed_tools=list(allowed),
            load_prompts=False,
        ) as tool,
    ):
        yield tool
