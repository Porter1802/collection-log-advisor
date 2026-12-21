
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from cla.db import models as m
from cla.db.models import utcnow
from cla.engine.model import Activity, Dataset, MapRow, Slot


def save_dataset(s: Session, ds: Dataset, content_hash: str) -> int:
    row = m.Dataset(
        sheet_version=ds.version,
        sheet_date=ds.date,
        content_hash=content_hash,
        is_active=False,
        fetched_at=utcnow(),
    )
    s.add(row)
    s.flush()
    did = row.id
    s.add_all(
        m.Activity(
            dataset_id=did, idx=a.idx, name=a.name, cph_main=a.cph_main,
            cph_iron=a.cph_iron, extra_hours=a.extra_hours, tags=list(a.tags),
            notes=a.notes, source=a.source,
        )
        for a in ds.activities
    )
    s.add_all(
        m.ActivityItem(
            dataset_id=did, activity_idx=r.activity_idx, seq=r.seq, item_id=r.item_id,
            requires_previous=r.requires_previous, exact=r.exact,
            independent=r.independent, drop_rate=r.drop_rate,
        )
        for r in ds.rows
    )
    s.add_all(
        m.Slot(dataset_id=did, item_id=sl.item_id, name=sl.name, difficulty=sl.difficulty)
        for sl in ds.slots.values()
    )
    s.flush()
    return did


def active_dataset(s: Session) -> tuple[int, str] | None:
    row = s.execute(
        select(m.Dataset.id, m.Dataset.content_hash)
        .where(m.Dataset.is_active.is_(True))
        .order_by(m.Dataset.id.desc())
        .limit(1)
    ).first()
    return (row[0], row[1]) if row else None


def activate(s: Session, dataset_id: int) -> None:
    s.execute(update(m.Dataset).where(m.Dataset.id != dataset_id).values(is_active=False))
    s.execute(update(m.Dataset).where(m.Dataset.id == dataset_id).values(is_active=True))
    s.flush()


def load_dataset(s: Session, dataset_id: int) -> Dataset:
    d = s.get(m.Dataset, dataset_id)
    if d is None:
        raise KeyError(dataset_id)
    acts = s.scalars(
        select(m.Activity).where(m.Activity.dataset_id == dataset_id).order_by(m.Activity.row_id)
    )
    rows = s.scalars(
        select(m.ActivityItem)
        .where(m.ActivityItem.dataset_id == dataset_id)
        .order_by(m.ActivityItem.row_id)
    )
    slots = s.scalars(
        select(m.Slot).where(m.Slot.dataset_id == dataset_id).order_by(m.Slot.row_id)
    )
    return Dataset(
        version=d.sheet_version,
        date=d.sheet_date,
        activities=tuple(
            Activity(
                idx=a.idx, name=a.name, cph_main=a.cph_main, cph_iron=a.cph_iron,
                extra_hours=a.extra_hours, tags=tuple(a.tags), notes=a.notes, source=a.source,
            )
            for a in acts
        ),
        rows=tuple(
            MapRow(
                activity_idx=r.activity_idx, seq=r.seq, item_id=r.item_id,
                requires_previous=r.requires_previous, exact=r.exact,
                independent=r.independent, drop_rate=r.drop_rate,
            )
            for r in rows
        ),
        slots={sl.item_id: Slot(sl.item_id, sl.name, sl.difficulty) for sl in slots},
    )


def prune_datasets(s: Session, keep: int) -> None:
    """Keep `keep` datasets in total: the active one, then the newest by id."""
    active = active_dataset(s)
    kept = {active[0]} if active else set()
    for did in s.scalars(select(m.Dataset.id).order_by(m.Dataset.id.desc())):
        if len(kept) >= keep:
            break
        kept.add(did)
    newest = kept
    doomed = list(s.scalars(select(m.Dataset.id).where(m.Dataset.id.not_in(newest))))
    if not doomed:
        return
    for table in (m.Activity, m.ActivityItem, m.Slot):
        s.execute(delete(table).where(table.dataset_id.in_(doomed)))
    s.execute(
        update(m.ImportAttempt)
        .where(m.ImportAttempt.dataset_id.in_(doomed))
        .values(dataset_id=None)
    )
    s.execute(delete(m.Dataset).where(m.Dataset.id.in_(doomed)))
    s.flush()


def start_attempt(s: Session) -> int:
    row = m.ImportAttempt(started_at=utcnow())
    s.add(row)
    s.commit()
    return row.id


def finish_attempt(
    s: Session, attempt_id: int, ok: bool, error: str | None, dataset_id: int | None
) -> None:
    s.execute(
        update(m.ImportAttempt)
        .where(m.ImportAttempt.id == attempt_id)
        .values(finished_at=utcnow(), ok=ok, error=error, dataset_id=dataset_id)
    )
    s.commit()


def latest_attempt(s: Session) -> m.ImportAttempt | None:
    return s.scalars(select(m.ImportAttempt).order_by(m.ImportAttempt.id.desc()).limit(1)).first()
