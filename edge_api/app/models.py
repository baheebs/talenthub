import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class JobSubscription(Base):
    """A candidate's saved alert filter. This is the edge service's own data."""

    __tablename__ = "job_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Logical reference to accounts_user.id in the core DB — NOT a foreign key.
    # (Separate databases: cross-DB FKs are impossible; we link by convention.)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    # e.g. {"title_contains": "backend", "skills": ["python"], "salary_min": 80000, "location": ""}
    filters: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Notification(Base):
    """Durable record of a delivered alert / state change.

    Push (websocket) is for presence; this table is the fallback for when
    the user was offline. Fetched via GET /notifications.
    """

    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    type: Mapped[str] = mapped_column(String(60), index=True)  # "job.match" | "application.state_changed"
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EventLog(Base):
    """Idempotency guard: one row per event_id ever seen.

    If Redis ever redelivers an event, the consumer checks here and skips.
    """

    __tablename__ = "event_log"

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    type: Mapped[str] = mapped_column(String(60))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )