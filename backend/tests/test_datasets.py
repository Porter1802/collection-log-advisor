from sqlalchemy import func, select

from cla.db import models
from cla.db.datasets import (
    active_dataset,
    activate,
    finish_attempt,
    latest_attempt,
    load_dataset,
    prune_datasets,
    save_dataset,
    start_attempt,
)
from cla.importer.validate import content_hash


def test_round_trip(session_factory, mini_ds):
    with session_factory() as s:
        did = save_dataset(s, mini_ds, content_hash(mini_ds))
        s.commit()
        assert load_dataset(s, did) == mini_ds
        assert list(load_dataset(s, did).slots) == list(mini_ds.slots)


def test_activate_and_active(session_factory, mini_ds):
    with session_factory() as s:
        assert active_dataset(s) is None
        a = save_dataset(s, mini_ds, "h1")
        b = save_dataset(s, mini_ds, "h2")
        activate(s, a)
        assert active_dataset(s) == (a, "h1")
        activate(s, b)
        s.commit()
        assert active_dataset(s) == (b, "h2")


def test_prune_keeps_newest_and_active(session_factory, mini_ds):
    with session_factory() as s:
        ids = [save_dataset(s, mini_ds, f"h{i}") for i in range(3)]
        activate(s, ids[0])
        prune_datasets(s, 2)
        s.commit()
        left = set(s.scalars(select(models.Dataset.id)))
        assert left == {ids[0], ids[2]}
        for table in (models.Activity, models.ActivityItem, models.Slot):
            owners = set(s.scalars(select(table.dataset_id)))
            assert owners <= left
        assert s.scalar(select(func.count()).select_from(models.Slot)) == 2 * len(mini_ds.slots)


def test_attempts(session_factory):
    with session_factory() as s:
        assert latest_attempt(s) is None
        a = start_attempt(s)
        finish_attempt(s, a, False, "boom", None)
        b = start_attempt(s)
        row = latest_attempt(s)
        assert row.id == b and row.finished_at is None
        finish_attempt(s, b, True, None, None)
        row = latest_attempt(s)
        assert row.ok is True and row.started_at.tzinfo is not None
        assert row.finished_at.tzinfo is not None
