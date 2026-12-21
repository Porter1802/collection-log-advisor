"""Profiles, cached player logs and per-RSN overrides.

All functions take an open session and never commit; callers commit.
Functions other than `get_or_create_profile` take an already-normalised key.
"""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from cla.db import models
from cla.db.models import utcnow
from cla.engine.model import RateOverride
from cla.rsn import normalize_rsn
from cla.temple.client import TempleLog, TempleStats


def get_or_create_profile(s: Session, rsn_display: str) -> models.Profile:
    key = normalize_rsn(rsn_display)
    display = " ".join(rsn_display.split())
    p = s.get(models.Profile, key)
    if p is None:
        p = models.Profile(rsn_key=key, display_name=display)
        s.add(p)
    else:
        p.display_name = display
    p.last_viewed_at = utcnow()
    s.flush()
    return p


def get_log(s: Session, key: str) -> models.PlayerLog | None:
    return s.get(models.PlayerLog, key)


def log_items(log: models.PlayerLog) -> dict[int, int]:
    """Cached items with int keys (JSON storage stringifies them)."""
    return {int(k): v for k, v in log.items.items()}


def completed_ids(log: models.PlayerLog | None) -> frozenset[int]:
    return frozenset(log_items(log)) if log is not None else frozenset()


def upsert_log(s: Session, key: str, log: TempleLog, at: datetime) -> None:
    row = s.get(models.PlayerLog, key)
    items = {str(k): v for k, v in log.items.items()}
    dates = {str(k): v for k, v in log.dates.items()}
    if row is None:
        s.add(
            models.PlayerLog(
                rsn_key=key, fetched_at=at, total_finished=log.total, items=items, dates=dates
            )
        )
    else:
        row.fetched_at = at
        row.total_finished = log.total
        row.items = items
        row.dates = dates
    s.flush()


def set_sync_error(s: Session, key: str, msg: str | None) -> None:
    p = s.get(models.Profile, key)
    if p is not None:
        p.last_sync_error = msg
        s.flush()


def list_profiles(s: Session, limit: int = 20) -> list[models.Profile]:
    q = (
        select(models.Profile)
        .order_by(models.Profile.last_viewed_at.desc(), models.Profile.rsn_key)
        .limit(limit)
    )
    return list(s.scalars(q))


def item_overrides(s: Session, key: str) -> frozenset[int]:
    q = select(models.ItemOverride.item_id).where(models.ItemOverride.rsn_key == key)
    return frozenset(s.scalars(q))


def set_item_override(s: Session, key: str, item_id: int, on: bool) -> None:
    row = s.get(models.ItemOverride, (key, item_id))
    if on and row is None:
        s.add(models.ItemOverride(rsn_key=key, item_id=item_id))
    elif not on and row is not None:
        s.delete(row)
    s.flush()


def rate_overrides(s: Session, key: str) -> dict[str, RateOverride]:
    rows = s.scalars(select(models.RateOverride).where(models.RateOverride.rsn_key == key))
    return {r.activity_name: RateOverride(cph=r.cph, extra_hours=r.extra_hours) for r in rows}


def set_rate_override(s: Session, key: str, name: str, ov: RateOverride | None) -> None:
    row = s.get(models.RateOverride, (key, name))
    if ov is None:
        if row is not None:
            s.delete(row)
    elif row is None:
        s.add(
            models.RateOverride(
                rsn_key=key, activity_name=name, cph=ov.cph, extra_hours=ov.extra_hours
            )
        )
    else:
        row.cph = ov.cph
        row.extra_hours = ov.extra_hours
    s.flush()


def set_ironman(s: Session, key: str, value: bool) -> None:
    p = s.get(models.Profile, key)
    if p is not None:
        p.is_ironman = value
        s.flush()


def log_dates(log: models.PlayerLog | None) -> dict[int, int]:
    """{item id: unix seconds obtained}, empty when Temple gave no dates."""
    return {int(k): v for k, v in (log.dates or {}).items()} if log is not None else {}


def get_stats(s: Session, key: str) -> models.PlayerStats | None:
    return s.get(models.PlayerStats, key)


def upsert_stats(s: Session, key: str, stats: TempleStats, at: datetime) -> None:
    row = s.get(models.PlayerStats, key)
    if row is None:
        s.add(models.PlayerStats(rsn_key=key, fetched_at=at, levels=stats.levels, kc=stats.kc))
    else:
        row.fetched_at, row.levels, row.kc = at, stats.levels, stats.kc
    s.flush()


def goals(s: Session, key: str) -> tuple[frozenset[int], frozenset[str]]:
    """(pinned item ids, pinned activity names)."""
    rows = list(s.scalars(select(models.Goal).where(models.Goal.rsn_key == key)))
    return (
        frozenset(int(g.ref) for g in rows if g.kind == "slot"),
        frozenset(g.ref for g in rows if g.kind == "activity"),
    )


def set_goal(s: Session, key: str, kind: str, ref: str, on: bool) -> None:
    _set_flag(s, models.Goal, on, rsn_key=key, kind=kind, ref=ref)


def hidden_activities(s: Session, key: str) -> frozenset[str]:
    h = models.HiddenActivity
    return frozenset(s.scalars(select(h.activity_name).where(h.rsn_key == key)))


def set_hidden(s: Session, key: str, name: str, on: bool) -> None:
    _set_flag(s, models.HiddenActivity, on, rsn_key=key, activity_name=name)


def missing_quests(s: Session, key: str) -> frozenset[str]:
    q = models.MissingQuest
    return frozenset(s.scalars(select(q.quest).where(q.rsn_key == key)))


def set_missing_quests(s: Session, key: str, quests: set[str]) -> None:
    s.execute(delete(models.MissingQuest).where(models.MissingQuest.rsn_key == key))
    s.add_all(models.MissingQuest(rsn_key=key, quest=q) for q in sorted(quests))
    s.flush()


def item_progress(s: Session, key: str) -> dict[tuple[str, int], float]:
    p = models.ItemProgress
    return {(r.activity_name, r.item_id): r.done for r in s.scalars(select(p).where(p.rsn_key == key))}


def set_item_progress(s: Session, key: str, name: str, item_id: int, done: float | None) -> None:
    row = s.get(models.ItemProgress, (key, name, item_id))
    if not done:
        if row is not None:
            s.delete(row)
    elif row is None:
        s.add(models.ItemProgress(rsn_key=key, activity_name=name, item_id=item_id, done=done))
    else:
        row.done = done
    s.flush()


def _set_flag(s: Session, model, on: bool, **pk) -> None:
    """Insert or delete a row whose whole content is its primary key."""
    row = s.get(model, pk)
    if on and row is None:
        s.add(model(**pk))
    elif not on and row is not None:
        s.delete(row)
    s.flush()
