import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)


def _tenant() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"))


def _user() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = _pk()
    created_at: Mapped[datetime] = _now()


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    # Keyed hash of the Epsilon ID (Clerk) user id. No email, name or password is kept here.
    subject_lookup: Mapped[str] = mapped_column(String(64), unique=True)
    wrapped_dek: Mapped[bytes] = mapped_column(LargeBinary)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _now()


class Session(Base):
    __tablename__ = "sessions"
    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# Everything below carries tenant_id and user_id and is protected by row-level security.


class Consent(Base):
    __tablename__ = "consents"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    purpose: Mapped[str] = mapped_column(String(32))
    policy_version: Mapped[str] = mapped_column(String(32))
    granted_at: Mapped[datetime] = _now()
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    source: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = _now()
    imported: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    excluded_third_party: Mapped[int] = mapped_column(Integer, default=0)
    range_start: Mapped[date | None] = mapped_column(Date)
    range_end: Mapped[date | None] = mapped_column(Date)


class ActivityEvent(Base):
    """One of the user's own posts, reduced to derived features. The text is never stored."""

    __tablename__ = "activity_events"
    __table_args__ = (UniqueConstraint("user_id", "fingerprint"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="CASCADE"), index=True
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    features_enc: Mapped[bytes] = mapped_column(LargeBinary)


class Checkin(Base):
    __tablename__ = "checkins"
    __table_args__ = (UniqueConstraint("user_id", "local_date"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    local_date: Mapped[date] = mapped_column(Date)
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)
    updated_at: Mapped[datetime] = _now()


class AlertSettings(Base):
    __tablename__ = "alert_settings"
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[uuid.UUID] = _tenant()
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    min_effect: Mapped[float] = mapped_column(Float, default=1.5)
    min_signals: Mapped[int] = mapped_column(Integer, default=2)
    weekly_summary: Mapped[bool] = mapped_column(Boolean, default=True)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (UniqueConstraint("user_id", "as_of"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    as_of: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = _now()
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class WeeklySummary(Base):
    __tablename__ = "weekly_summaries"
    __table_args__ = (UniqueConstraint("user_id", "week_start"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    week_start: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = _now()
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class MemoirChapter(Base):
    """A chapter the user wrote. Title, body, timeline dates and journal links are sealed."""

    __tablename__ = "memoir_chapters"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class MemoirRevision(Base):
    __tablename__ = "memoir_revisions"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    chapter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("memoir_chapters.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = _now()
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class StudyProtocol(Base):
    """The user's own N-of-1 observation plan: questions and phases they or a clinician set."""

    __tablename__ = "study_protocols"
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[uuid.UUID] = _tenant()
    updated_at: Mapped[datetime] = _now()
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class StudyEntry(Base):
    __tablename__ = "study_entries"
    __table_args__ = (UniqueConstraint("user_id", "local_date"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    local_date: Mapped[date] = mapped_column(Date)
    updated_at: Mapped[datetime] = _now()
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class MealProfile(Base):
    __tablename__ = "meal_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[uuid.UUID] = _tenant()
    updated_at: Mapped[datetime] = _now()
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class MealDay(Base):
    __tablename__ = "meal_days"
    __table_args__ = (UniqueConstraint("user_id", "local_date"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    local_date: Mapped[date] = mapped_column(Date)
    updated_at: Mapped[datetime] = _now()
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class GroceryList(Base):
    __tablename__ = "grocery_lists"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    created_at: Mapped[datetime] = _now()
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)


class AuditEvent(Base):
    """What was done with the user's data, visible to the user. Never holds personal content."""

    __tablename__ = "audit_events"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = _user()
    action: Mapped[str] = mapped_column(String(48))
    created_at: Mapped[datetime] = _now()
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)


class DeletionReceipt(Base):
    """Proof that an erasure ran. Holds no identifier of the erased person."""

    __tablename__ = "deletion_receipts"
    id: Mapped[uuid.UUID] = _pk()
    deleted_at: Mapped[datetime] = _now()
    rows_removed: Mapped[int] = mapped_column(Integer, default=0)


RLS_TABLES = [
    "consents",
    "import_batches",
    "activity_events",
    "checkins",
    "alert_settings",
    "alerts",
    "weekly_summaries",
    "memoir_chapters",
    "memoir_revisions",
    "study_protocols",
    "study_entries",
    "meal_profiles",
    "meal_days",
    "grocery_lists",
    "audit_events",
]
