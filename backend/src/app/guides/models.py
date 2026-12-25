"""Tables for stored guides (issue #436). A place is its Wikidata ID, so one guide serves a place
listed under two countries."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# What a passage is found by: its headings weigh more than its words.
SEARCH_VECTOR = (
    "setweight(to_tsvector('english'::regconfig, section || ' ' || heading), 'A') || "
    "setweight(to_tsvector('english'::regconfig, text), 'B')"
)


class Guide(Base):
    """The one revision of a place's guide that Layover holds."""

    __tablename__ = "guides"

    place_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(BigInteger)
    revised_on: Mapped[date] = mapped_column(Date)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GuidePassageRow(Base):
    __tablename__ = "guide_passages"
    # Every search is within one place, which this constraint's index finds: a few hundred rows,
    # searched without a text index.
    __table_args__ = (UniqueConstraint("place_id", "position", name="uq_guide_passages_place_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    place_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("guides.place_id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(Text)
    heading: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    search: Mapped[str] = mapped_column(TSVECTOR, Computed(SEARCH_VECTOR, persisted=True))


class GuideRetry(Base):
    """When a place's guide may next be asked for, after a fetch that stored nothing. In the
    database, so every server process waits."""

    __tablename__ = "guide_retries"

    place_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    not_before: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # True: the last try failed. False: the place had no usable guide.
    failed: Mapped[bool] = mapped_column(Boolean)
