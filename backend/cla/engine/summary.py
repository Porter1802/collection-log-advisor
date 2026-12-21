from collections import Counter

from cla.engine.model import Dataset, DifficultyStat, SlotRow, Stats

MAX_DIFFICULTY = 10


def compute_stats(ds: Dataset, completed: frozenset[int]) -> Stats:
    counts: Counter[int] = Counter()
    done: Counter[int] = Counter()
    for item_id, slot in ds.slots.items():
        counts[slot.difficulty] += 1
        if item_id in completed:
            done[slot.difficulty] += 1
    by_difficulty = []
    cum_count = cum_done = 0
    for d in range(1, MAX_DIFFICULTY + 1):
        cum_count += counts[d]
        cum_done += done[d]
        by_difficulty.append(DifficultyStat(d, counts[d], done[d], cum_count, cum_done))
    return Stats(
        completed=sum(1 for i in ds.slots if i in completed),
        total=len(ds.slots),
        by_difficulty=tuple(by_difficulty),
    )


def slot_rows(
    ds: Dataset, temple_items: frozenset[int], overrides: frozenset[int]
) -> list[SlotRow]:
    mapped: dict[int, set[int]] = {}
    for r in ds.rows:
        mapped.setdefault(r.item_id, set()).add(r.activity_idx)
    out = []
    for item_id, slot in ds.slots.items():
        in_temple = item_id in temple_items
        overridden = item_id in overrides
        out.append(
            SlotRow(
                item_id=item_id,
                name=slot.name,
                difficulty=slot.difficulty,
                completed=in_temple or overridden,
                source="temple" if in_temple else "override" if overridden else None,
                overridden=overridden,
                activity_count=len(mapped.get(item_id, ())),
            )
        )
    return out
