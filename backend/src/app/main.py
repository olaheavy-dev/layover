"""The FastAPI app; `fastapi dev` and `fastapi run` find it through [tool.fastapi].

create_app builds a fresh app (tests build one per test); resources that live as long as the
process (the database engine, model clients) are opened and closed in lifespan.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, MutableMapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.telemetry import TelemetryConfig

from app import api, db, health
from app.agents import advice
from app.agents.baseline import Baseline
from app.agents.models import AgentModels
from app.agents.supervisor import Team
from app.explore import places as explore_places
from app.explore.cache import SourceCache
from app.facts import registry as fact_registry
from app.facts import scripted as scripted_facts
from app.facts.asking import FactAccess
from app.guides.asking import guide_search
from app.guides.vectors import guide_vectors
from app.limits import BodyLimit, SecurityHeaders
from app.llm.core.errors import install_failure_handlers
from app.llm.maf.gateway import Gateway
from app.log import REQUEST_ID_HEADER, configure_logging, request_context
from app.mcp.server import build_server
from app.mcp.server import http_app as mcp_http_app
from app.problems import UnhandledErrors, install_problem_handlers
from app.settings import Settings, get_settings
from app.sources import fcdo, time_difference
from app.tools import search_query
from app.tools.query_check import WebSearch
from app.tracing import export_requested, instrument_database

# The recorded Tavily reply the scripted web search answers from. A copy of
# backend/tests/recorded/tavily/lisbon-public-transport.json (a test keeps them equal), so the app
# never reads the tests folder.
SCRIPTED_SEARCH = Path(__file__).resolve().parent / "data" / "scripted_search_lisbon.json"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine = db.create_engine(app.state.settings)
    app.state.engine = engine
    app.state.sessionmaker = db.create_sessionmaker(engine)
    settings: Settings = app.state.settings
    # The budget's own small pool: a request holding a session from the main pool must never
    # wait on that same pool to reserve or settle a model call.
    budget_engine = db.create_engine(settings, pool_size=2, max_overflow=3)
    app.state.budget_sessionmaker = db.create_sessionmaker(budget_engine)
    # Looked up per call, so tests can swap it after startup.
    app.state.gateway = Gateway(settings, lambda: app.state.budget_sessionmaker)
    # Layover's agents: one gateway per model, under the monthly limit (app/agents/models.py).
    # The chat routes read `team` per request, so tests can swap it.
    app.state.agent_models = AgentModels(settings, lambda: app.state.budget_sessionmaker)
    # The checked web search (app/tools/query_check.py): Tavily's key from settings only. Layover's
    # MCP server (built in create_app) serves it, and the agents reach the server in process.
    # With CHAT_REPLIES=scripted it answers from a recorded reply instead and calls no one.
    scripted = settings.chat_mode == "scripted"
    app.state.web_search = (
        WebSearch.with_fixture(app.state.sessionmaker, SCRIPTED_SEARCH)
        if scripted
        else WebSearch.with_tavily(app.state.sessionmaker, settings.tavily_api_key)
    )
    # The place list (its size limit is checked in tests/data/test_places.py) is read and indexed
    # here, once, so the first web question does not block the event loop while it loads
    # (app/tools/search_query.py).
    search_query.warm()
    explore_places.warm()
    # One client for Explore's outside sources (Overpass, Wikivoyage). Overpass calls go one at a
    # time per server process (a slot in app/sources/osm_dining.py), each with a User-Agent that
    # names the project. Looked up per request, so tests can swap it.
    app.state.explore_client = httpx.AsyncClient()
    # The facts that fill a trip's panel (app/facts/, app/api/facts.py): the time zone map is
    # loaded once, here, and their outside calls share one client. Scripted, every fact is a
    # fixture and nothing is called. Looked up per request, so tests can swap both.
    time_difference.warm()
    app.state.facts_client = httpx.AsyncClient()
    app.state.fact_sources = scripted_facts.SOURCES if scripted else fact_registry.SOURCES
    # The travel guides the chat quotes (app/guides/). Search by meaning is off unless
    # GUIDE_VECTORS is set: then there is one model for the process, loaded when first used.
    # Scripted, a question gets a made-up card and nothing is fetched.
    vectors = guide_vectors(settings)
    app.state.guides = (
        scripted_facts.read_guide
        if scripted
        else guide_search(
            lambda: app.state.facts_client, lambda: app.state.sessionmaker, vectors=vectors
        )
    )
    # With no Tavily key the team has no search: web questions get "I can't help with that yet",
    # never a run error that each Try again would repeat (and pay a classifier call for). Scripted,
    # the team always has one (the recorded one).
    search = app.state.web_search if scripted or settings.tavily_api_key else None
    # Entry and safety answers read the official page; a scripted app reads a made-up one.
    advise = advice.answerer(
        scripted_facts.read_advice if scripted else fcdo.reader(lambda: app.state.facts_client)
    )
    # AGENT_DESIGN=baseline (the evaluations only; production refuses it) answers with one agent
    # on the same tools instead of the team. `run_chat` takes either.
    app.state.team = (
        Baseline.on(
            app.state.agent_models, server=app.state.mcp_server, search=search, advise=advise
        )
        if settings.agent_design == "baseline"
        else Team.on(
            app.state.agent_models, server=app.state.mcp_server, search=search, advise=advise
        )
    )
    # Query spans only when a trace export is set up (or a provider was passed in, as tests do).
    provider = app.state.tracer_provider
    app.state.database_traced = provider is not None or (
        app.state.settings.app_env != "test" and export_requested(os.environ)
    )
    uninstrument = instrument_database(provider) if app.state.database_traced else None
    try:
        # The MCP server's streamable HTTP sessions (served at /mcp/; closed in production).
        async with app.state.mcp_server.session_manager.run():
            yield
    finally:
        if uninstrument:
            uninstrument()
        await app.state.explore_client.aclose()
        await app.state.facts_client.aclose()
        if vectors is not None:
            await vectors.close()
        await app.state.gateway.aclose()
        await app.state.agent_models.aclose()
        await budget_engine.dispose()
        await engine.dispose()


async def _database_ready(app: FastAPI) -> None:
    await db.ping(app.state.engine)


def _not_health(scope: MutableMapping[str, Any]) -> bool:
    # Probes hit /health every few seconds; their spans and metrics would drown the real traffic.
    return str(scope.get("path", "")).startswith("/health/")


def telemetry_config(
    settings: Settings, overrides: TelemetryConfig | None = None
) -> TelemetryConfig:
    """FastAPI's native OpenTelemetry: request spans, HTTP metrics and exception logs. Nothing is
    exported until FASTAPI_OTEL_AUTO_CONFIGURE=true and OTEL_EXPORTER_OTLP_ENDPOINT are set (or a
    provider is passed in); tests never export."""
    config: TelemetryConfig = {"exclude": _not_health}
    if settings.app_env == "test":
        config["auto_configure"] = False
    return {**config, **(overrides or {})}


def create_app(
    settings: Settings | None = None, *, telemetry: TelemetryConfig | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)
    docs = settings.docs_on
    app = FastAPI(
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
        telemetry=telemetry_config(settings, telemetry),
    )
    app.state.settings = settings
    app.state.tracer_provider = (telemetry or {}).get("tracer_provider")
    app.state.readiness_checks = {}
    install_problem_handlers(app)
    # Registered before request_context, which therefore wraps it: a 413 still gets an access line.
    app.add_middleware(BodyLimit, max_bytes=settings.max_request_bytes)
    # Model-call failures: the core's neutral errors (the MAF adapter raises no others).
    install_failure_handlers(app)
    app.middleware("http")(request_context)
    # Outside request_context (so it knows the request id), inside CORS and the headers (so an
    # unexpected 500 still carries them).
    app.add_middleware(UnhandledErrors)
    # Outermost, in this order: hosts are checked first, then CORS answers preflights.
    app.add_middleware(SecurityHeaders)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
        )
    if settings.allowed_hosts != ["*"]:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.include_router(health.router)
    app.include_router(api.router)
    # Layover's own MCP server (decision 0009): its web search is looked up per call, so tests can
    # swap it after startup.
    app.state.mcp_server = build_server(
        lambda query: app.state.web_search(query),
        # The research agent's `place_fact`: the same sources as the trip's panel.
        facts=FactAccess(
            sources=lambda: app.state.fact_sources,
            client=lambda: app.state.facts_client,
            cache=lambda: SourceCache(app.state.sessionmaker),
            guides=lambda place, question: app.state.guides(place, question),
        ),
    )
    app.mount(
        "/mcp",
        mcp_http_app(app.state.mcp_server, lambda: app.state.settings.app_env == "production"),
    )
    health.add_readiness_check(app, "database", lambda: _database_ready(app))
    return app


app = create_app()
