"""Dataset-level sanity checks and content hash."""

import hashlib
import json
from dataclasses import dataclass

from cla.engine.model import Dataset

MIN_FRACTION = 0.9


@dataclass(frozen=True, slots=True)
class DatasetCounts:
    activities: int
    rows: int
    slots: int


def dataset_counts(ds: Dataset) -> DatasetCounts:
    return DatasetCounts(len(ds.activities), len(ds.rows), len(ds.slots))


def validate_dataset(ds: Dataset, previous: DatasetCounts | None) -> list[str]:
    """Return rejection reasons; empty means valid."""
    now = dataset_counts(ds)
    reasons: list[str] = []
    for label, cur, prev in (
        ("Activity details", now.activities, previous.activities if previous else 0),
        ("Activity map", now.rows, previous.rows if previous else 0),
        ("List of log slots", now.slots, previous.slots if previous else 0),
    ):
        if cur == 0:
            reasons.append(f"{label}: no data rows")
        elif previous is not None and cur < MIN_FRACTION * prev:
            reasons.append(
                f"{label}: {cur} rows is below 90% of the active dataset's {prev} rows"
            )
    return reasons


def content_hash(ds: Dataset) -> str:
    payload = {
        "version": ds.version,
        "date": ds.date,
        "activities": [
            [a.idx, a.name, a.cph_main, a.cph_iron, a.extra_hours, list(a.tags), a.notes, a.source]
            for a in ds.activities
        ],
        "rows": [
            [r.activity_idx, r.seq, r.item_id, r.requires_previous, r.exact, r.independent, r.drop_rate]
            for r in ds.rows
        ],
        "slots": [[s.item_id, s.name, s.difficulty] for s in ds.slots.values()],
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
