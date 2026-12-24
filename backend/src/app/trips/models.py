"""Tables for working trips (decision: PostgreSQL, so a reload continues the trip)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import text as sa_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (CheckConstraint("open_question = 'place'", name="open_question"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # The trip's place (a `TripPlace`), set only after the traveller agrees; SQL NULL until then.
    place: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # The IDs of places the traveller answered "Not yet" to, so they are not offered again.
    declined_places: Mapped[list[str]] = mapped_column(JSONB, server_default=sa_text("'[]'::jsonb"))
    # A question waiting for the traveller's next message: "place" (which town?) or SQL NULL.
    open_question: Mapped[str | None] = mapped_column(String(16))


class TripMessage(Base):
    __tablename__ = "trip_messages"
    __table_args__ = (
        UniqueConstraint("trip_id", "seq", name="uq_trip_messages_seq"),
        UniqueConstraint("trip_id", "client_message_id", name="uq_trip_messages_client_message_id"),
        # One Layover reply per traveller message, linked by that message's ID (not its position).
        UniqueConstraint("trip_id", "reply_to_client_message_id", name="uq_trip_messages_reply_to"),
        # Finds a retried first message (`find_retried_trip`, #178).
        Index(
            "ix_trip_messages_first_client_message_id",
            "client_message_id",
            postgresql_where=sa_text("seq = 1"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(16))
    client_message_id: Mapped[str | None] = mapped_column(String(200))
    # On a Layover reply: the `client_message_id` of the traveller message it answers.
    reply_to_client_message_id: Mapped[str | None] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    widgets: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=sa_text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TripBrief(Base):
    __tablename__ = "trip_briefs"

    trip_id: Mapped[str] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True
    )
    brief: Mapped[dict[str, Any]] = mapped_column(JSONB)
    state: Mapped[str | None] = mapped_column(String(16))
    departure: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TripPin(Base):
    """A side answer pinned to the trip: the stored widget's place, never a copy of it."""

    __tablename__ = "trip_pins"

    trip_id: Mapped[str] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True
    )
    message_seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    widget_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(64))
    pinned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # The trip's place when the card was pinned, "" for none (a key column cannot be NULL). Part
    # of the key: a pin never moves, so one card can be pinned under each of two places.
    place_id: Mapped[str] = mapped_column(String(32), primary_key=True, server_default="")
    place_name: Mapped[str | None] = mapped_column(Text)


class TripFact(Base):
    """One fact about one of the trip's places, kept so a reload or a return to the place shows
    it again. A SQL NULL `widget` means the fact does not apply to the place."""

    __tablename__ = "trip_facts"

    trip_id: Mapped[str] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True
    )
    place_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(64), primary_key=True)
    # What the answer was fetched for: a dated fact's month key, followed for a clock fact by the
    # releases it was calculated from (`facts.clock_params`).
    params: Mapped[str] = mapped_column(Text)
    widget: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
