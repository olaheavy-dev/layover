"""Tables for working trips (decision: PostgreSQL, so a reload continues the trip)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy import text as sa_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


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
