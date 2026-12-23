"""Tables for the cache of outside answers (Explore, issue #326; Open-Meteo, #432)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class SourceCacheRow(Base):
    """One outside source's answer for one place (how long it is good for is the caller's)."""

    __tablename__ = "source_cache"

    source: Mapped[str] = mapped_column(String(32), primary_key=True)
    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SourceCallDay(Base):
    """How many uncached calls one outside source has had on one (UTC) day."""

    __tablename__ = "source_call_day"

    source: Mapped[str] = mapped_column(String(32), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    calls: Mapped[int] = mapped_column(Integer)


class SourceCall(Base):
    """Calls sent to a source with limits, each with its weight, for the last day."""

    __tablename__ = "source_calls"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cost: Mapped[int] = mapped_column(Integer)

    __table_args__ = (Index("ix_source_calls_source_at", source, at),)
