"""SQLAlchemy tables (spec section 10). All timestamps are aware UTC."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class UTCDateTime(TypeDecorator):
    """Stores naive UTC; returns timezone-aware UTC datetimes."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime; use timezone-aware UTC")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Dataset(Base):
    __tablename__ = "dataset"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sheet_version: Mapped[str] = mapped_column(String)
    sheet_date: Mapped[str | None] = mapped_column(String, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    content_hash: Mapped[str] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)


class Activity(Base):
    __tablename__ = "activity"

    row_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    idx: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String)
    cph_main: Mapped[float | None] = mapped_column(Float, nullable=True)
    cph_iron: Mapped[float | None] = mapped_column(Float, nullable=True)
    extra_hours: Mapped[float] = mapped_column(Float)
    tags: Mapped[list] = mapped_column(JSON)
    notes: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)

    __table_args__ = (Index("ix_activity_dataset", "dataset_id"),)


class ActivityItem(Base):
    __tablename__ = "activity_item"

    row_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    activity_idx: Mapped[int] = mapped_column(Integer)
    seq: Mapped[int] = mapped_column(Integer)
    item_id: Mapped[int] = mapped_column(Integer)
    requires_previous: Mapped[bool] = mapped_column(Boolean)
    exact: Mapped[bool] = mapped_column(Boolean)
    independent: Mapped[bool] = mapped_column(Boolean)
    drop_rate: Mapped[float] = mapped_column(Float)

    __table_args__ = (Index("ix_activity_item_dataset", "dataset_id", "activity_idx"),)


class Slot(Base):
    __tablename__ = "slot"

    row_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    item_id: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String)
    difficulty: Mapped[int] = mapped_column(Integer)

    __table_args__ = (Index("ix_slot_dataset", "dataset_id"),)


class ImportAttempt(Base):
    __tablename__ = "import_attempt"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    dataset_id: Mapped[int | None] = mapped_column(
        ForeignKey("dataset.id", ondelete="SET NULL"), nullable=True
    )


class Profile(Base):
    __tablename__ = "profile"

    rsn_key: Mapped[str] = mapped_column(String, primary_key=True)
    display_name: Mapped[str] = mapped_column(String)
    is_ironman: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_viewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_sync_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_sync_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class PlayerLog(Base):
    __tablename__ = "player_log"

    rsn_key: Mapped[str] = mapped_column(
        ForeignKey("profile.rsn_key", ondelete="CASCADE"), primary_key=True
    )
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime)
    total_finished: Mapped[int] = mapped_column(Integer)
    items: Mapped[dict] = mapped_column(JSON)
    # {item id: unix seconds}; null for logs cached before dates were stored
    dates: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class PlayerStats(Base):
    """Skill levels and boss/clue counts from Temple's hiscores mirror."""

    __tablename__ = "player_stats"

    rsn_key: Mapped[str] = mapped_column(
        ForeignKey("profile.rsn_key", ondelete="CASCADE"), primary_key=True
    )
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime)
    levels: Mapped[dict] = mapped_column(JSON)
    kc: Mapped[dict] = mapped_column(JSON)


class ItemOverride(Base):
    __tablename__ = "item_override"

    rsn_key: Mapped[str] = mapped_column(
        ForeignKey("profile.rsn_key", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[int] = mapped_column(Integer, primary_key=True)


class RateOverride(Base):
    __tablename__ = "rate_override"

    rsn_key: Mapped[str] = mapped_column(
        ForeignKey("profile.rsn_key", ondelete="CASCADE"), primary_key=True
    )
    activity_name: Mapped[str] = mapped_column(String, primary_key=True)
    cph: Mapped[float | None] = mapped_column(Float, nullable=True)
    extra_hours: Mapped[float | None] = mapped_column(Float, nullable=True)


class Goal(Base):
    """A pinned slot (ref = item id) or activity (ref = activity name)."""

    __tablename__ = "goal"

    rsn_key: Mapped[str] = mapped_column(
        ForeignKey("profile.rsn_key", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String, primary_key=True)
    ref: Mapped[str] = mapped_column(String, primary_key=True)


class HiddenActivity(Base):
    """An activity the player said "not interested" to."""

    __tablename__ = "hidden_activity"

    rsn_key: Mapped[str] = mapped_column(
        ForeignKey("profile.rsn_key", ondelete="CASCADE"), primary_key=True
    )
    activity_name: Mapped[str] = mapped_column(String, primary_key=True)


class MissingQuest(Base):
    """A quest the player has not done. Quests count as done unless listed here."""

    __tablename__ = "missing_quest"

    rsn_key: Mapped[str] = mapped_column(
        ForeignKey("profile.rsn_key", ondelete="CASCADE"), primary_key=True
    )
    quest: Mapped[str] = mapped_column(String, primary_key=True)


class ItemProgress(Base):
    """Completions already done towards a fixed-count slot."""

    __tablename__ = "item_progress"

    rsn_key: Mapped[str] = mapped_column(
        ForeignKey("profile.rsn_key", ondelete="CASCADE"), primary_key=True
    )
    activity_name: Mapped[str] = mapped_column(String, primary_key=True)
    item_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    done: Mapped[float] = mapped_column(Float)


class ReferenceBlob(Base):
    """Last good copy of an outside data source ("wiki", "prices")."""

    __tablename__ = "reference_blob"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    source_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime)
