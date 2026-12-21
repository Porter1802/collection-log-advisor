from pytest import approx

from cla.engine.calc import activity_detail, compute_activities
from cla.engine.model import Activity, Dataset, MapRow, PlayerState, RateOverride, Slot


def make_ds(activities, rows, slots):
    return Dataset(
        version="t",
        date=None,
        activities=tuple(activities),
        rows=tuple(rows),
        slots={i: Slot(i, f"Item {i}", d) for i, d in slots.items()},
    )


def act(idx, name, cph_main, cph_iron, extra):
    return Activity(idx, name, cph_main, cph_iron, extra, ("t",), "n", "s")


def row(idx, seq, item, k, exact=False, indep=False, rp=False):
    return MapRow(idx, seq, item, rp, exact, indep, k)


def player(completed=(), ironman=False, rates=None):
    return PlayerState(frozenset(completed), ironman, rates or {})


def only(results):
    assert len(results) == 1
    return results[0]


def mixed(cph_main=10):
    return make_ds(
        [act(1, "Mixed", cph_main, 5, 1)],
        [
            row(1, 1, 101, 100),
            row(1, 2, 102, 200),
            row(1, 3, 103, 50, indep=True),
            row(1, 4, 104, 500, exact=True),
        ],
        {101: 3, 102: 2, 103: 4, 104: 1},
    )


ds = mixed()
no_rate_ds = mixed(0)
chain_ds = make_ds(
    [act(2, "Chain", 4, 4, 2)],
    [
        row(2, 1, 201, 1, exact=True),
        row(2, 2, 202, 9, exact=True, rp=True),
        row(2, 3, 203, 40, exact=True, rp=True),
    ],
    {201: 2, 202: 3, 203: 1},
)
dup_ds = make_ds(
    [act(3, "Dup", 100, 100, 0)],
    [row(3, 1, 301, 81000), row(3, 2, 301, 75000, exact=True, indep=True)],
    {301: 1},
)


def test_mixed_nothing_completed():
    r = only(compute_activities(ds, player()))
    assert r.time_next_hours == approx(3.8818443804)
    assert r.time_next_sheet_hours == approx(6.0)
    assert r.fastest_item_id == 103 and r.easiest_item_id == 104 and r.difficulty == 1
    assert r.fastest_slot == "Item 103" and r.easiest_slot == "Item 104"
    assert (r.slots_left, r.slots_total, r.started, r.done) == (4, 4, False, False)


def test_mixed_started_drops_extra_improved_only():
    r = only(compute_activities(ds, player(completed={101})))
    assert r.time_next_hours == approx(4.016064257)
    assert r.time_next_sheet_hours == approx(6.0)
    assert r.started and r.pct_complete == approx(0.25)
    assert r.extra_hours == 1


def test_ironman_uses_iron_rate():
    assert only(compute_activities(ds, player(ironman=True))).time_next_sheet_hours == approx(11.0)


def test_iron_blank_falls_back_to_main():
    d = make_ds([act(1, "M", 10, None, 1)], [row(1, 1, 1, 10)], {1: 1})
    assert only(compute_activities(d, player(ironman=True))).cph == 10


def test_rate_override():
    r = only(compute_activities(ds, player(rates={"Mixed": RateOverride(cph=20, extra_hours=None)})))
    assert r.cph == 20 and r.cph_is_custom and not r.extra_is_custom
    assert r.time_next_sheet_hours == approx(3.5)


def test_extra_override():
    r = only(compute_activities(ds, player(rates={"Mixed": RateOverride(cph=None, extra_hours=0)})))
    assert r.extra_is_custom and not r.cph_is_custom and r.extra_hours == 0
    assert r.time_next_sheet_hours == approx(5.0)


def test_chain_locks_and_easiest_uses_active_rows():
    r = only(compute_activities(chain_ds, player()))
    assert r.time_next_hours == approx(2.25) and r.fastest_item_id == 201
    assert r.difficulty == 2 and r.easiest_item_id == 201


def test_chain_after_first_tier():
    r = only(compute_activities(chain_ds, player(completed={201})))
    assert r.time_next_hours == approx(2.25) and r.time_next_sheet_hours == approx(4.25)
    assert r.fastest_item_id == 202


def test_chain_all_done():
    r = only(compute_activities(chain_ds, player(completed={201, 202, 203})))
    assert r.done and r.time_next_hours is None and r.easiest_item_id is None
    assert r.fastest_item_id is None and r.pct_complete == 1.0


def test_duplicate_item_counts_once_and_exact_wins():
    r = only(compute_activities(dup_ds, player()))
    assert r.slots_total == 1 and r.time_next_hours == approx(750.0)
    assert r.time_next_sheet_hours == approx(750.0)
    assert r.fastest_item_id == 301


def test_no_rate():
    r = only(compute_activities(no_rate_ds, player()))
    assert r.time_next_hours is None and r.time_next_sheet_hours is None and not r.done


def test_detail_states():
    d = activity_detail(chain_ds, player(completed={201}), "Chain")
    assert [i.state for i in d.items] == ["completed", "active", "locked"]
    assert activity_detail(chain_ds, player(), "Nope") is None


def test_detail_defaults_ignore_overrides():
    d = activity_detail(ds, player(ironman=True, rates={"Mixed": RateOverride(20, 5)}), "Mixed")
    assert d.default_cph == 5 and d.default_extra_hours == 1
    assert d.result.cph == 20 and d.result.extra_hours == 5
    assert [i.item_id for i in d.items] == [101, 102, 103, 104]
    assert d.items[3].category == "exact" and d.items[3].k == 500


def test_free_neither_tier_k_zero():
    d = make_ds(
        [act(5, "Free", 10, 10, 1)],
        [row(5, 1, 501, 100), row(5, 2, 502, 0, rp=True)],
        {501: 1, 502: 1},
    )
    r = only(compute_activities(d, player()))
    assert r.time_next_hours == approx(11.0) and r.fastest_item_id == 501
    r = only(compute_activities(d, player(completed={501})))
    assert r.time_next_hours == 0.0
    assert r.time_next_sheet_hours == approx(1.0)
    assert r.fastest_item_id == 502
    assert activity_detail(d, player(completed={501}), "Free").items[1].category == "neither"


def test_fractional_exact_k():
    d = make_ds([act(6, "Frac", 10, 10, 0)], [row(6, 1, 601, 0.25, exact=True)], {601: 1})
    assert only(compute_activities(d, player())).time_next_hours == approx(0.025)


def test_random_fractional_k_clamped():
    d = make_ds([act(7, "Fr", 10, 10, 0)], [row(7, 1, 701, 0.5, indep=True)], {701: 1})
    assert only(compute_activities(d, player())).time_next_hours == approx(0.1)
