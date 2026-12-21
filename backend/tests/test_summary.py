from cla.engine.model import Activity, Dataset, DifficultyStat, MapRow, Slot
from cla.engine.summary import compute_stats, slot_rows


def make_ds():
    slots = {1: Slot(1, "A", 1), 2: Slot(2, "B", 1), 3: Slot(3, "C", 2), 4: Slot(4, "D", 5)}
    rows = (
        MapRow(1, 1, 1, False, False, False, 10),
        MapRow(1, 2, 2, False, False, False, 10),
        MapRow(2, 1, 2, False, False, False, 10),
        MapRow(2, 2, 3, False, False, False, 10),
    )
    acts = tuple(Activity(i, f"a{i}", 1, 1, 0, (), "", "") for i in (1, 2))
    return Dataset("t", None, acts, rows, slots)


def test_stats():
    s = compute_stats(make_ds(), frozenset({1, 99}))
    assert (s.completed, s.total) == (1, 4)
    assert len(s.by_difficulty) == 10
    assert s.by_difficulty[0] == DifficultyStat(1, 2, 1, 2, 1)
    assert s.by_difficulty[1].cum_count == 3
    assert s.by_difficulty[4] == DifficultyStat(5, 1, 0, 4, 1)
    assert s.by_difficulty[9] == DifficultyStat(10, 0, 0, 4, 1)


def test_slot_rows():
    rows = slot_rows(make_ds(), frozenset({1, 2}), frozenset({1, 3}))
    assert [r.item_id for r in rows] == [1, 2, 3, 4]
    r1, r2, r3, r4 = rows
    assert (r1.completed, r1.source, r1.overridden) == (True, "temple", True)
    assert (r2.source, r2.overridden) == ("temple", False)
    assert (r3.completed, r3.source, r3.overridden) == (True, "override", True)
    assert (r4.completed, r4.source) == (False, None)
    assert r2.activity_count == 2 and r1.activity_count == 1


def test_activity_count_is_distinct_activities():
    slots = {1: Slot(1, "A", 1), 2: Slot(2, "B", 1)}
    rows = (
        MapRow(1, 1, 1, False, False, False, 10),
        MapRow(1, 2, 1, False, False, False, 20),  # same item twice in one activity
        MapRow(2, 1, 1, False, False, False, 10),
        MapRow(1, 3, 2, False, False, False, 10),
    )
    acts = tuple(Activity(i, f"a{i}", 1, 1, 0, (), "", "") for i in (1, 2))
    out = {r.item_id: r.activity_count for r in slot_rows(Dataset("t", None, acts, rows, slots), frozenset(), frozenset())}
    assert out == {1: 2, 2: 1}
