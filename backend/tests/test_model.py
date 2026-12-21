import pytest

from cla.engine.model import Activity, Dataset, MapRow, Slot


def _act(idx, name):
    return Activity(idx, name, 10.0, None, 0.0, ("a",), "", "src")


def _row(idx, seq, **kw):
    d = dict(requires_previous=False, exact=False, independent=False, drop_rate=0.1)
    d.update(kw)
    return MapRow(idx, seq, 100 + seq, **d)


def test_dataset_indexes():
    ds = Dataset(
        "v1", None, (_act(1, "A"), _act(2, "B")),
        (_row(1, 2), _row(1, 1), _row(2, 1)), {100: Slot(100, "x", 1)},
    )
    assert [r.seq for r in ds.rows_for(1)] == [1, 2]
    assert ds.rows_for(99) == ()
    assert ds.activity_by_name("B").idx == 2
    assert ds.activity_by_name("b") is None


@pytest.mark.parametrize("exact,ind,cat", [
    (False, False, "neither"), (False, True, "independent"),
    (True, False, "exact"), (True, True, "exact_independent"),
])
def test_category(exact, ind, cat):
    assert _row(1, 1, exact=exact, independent=ind).category == cat
