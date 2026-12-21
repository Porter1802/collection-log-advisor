"""Engine: progress towards fixed slots, "started" proof, slot routes and tonight's picks."""

import dataclasses

from pytest import approx

from cla import requirements
from cla.engine.calc import activity_detail, compute_activities, slot_options
from cla.engine.model import PlayerState
from cla.engine.picks import compute_picks
from test_calc import act, chain_ds, make_ds, row


def state(completed=(), progress=None, completions=None):
    return PlayerState(frozenset(completed), False, {}, progress or {}, completions or {})


def hours(ds, p, name):
    return next(r.time_next_hours for r in compute_activities(ds, p) if r.name == name)


raid_ds = make_ds(
    [act(1, "Raid", 2, 2, 0)],
    [row(1, 1, 1, 100, exact=True), row(1, 2, 2, 400, exact=True, rp=True)],
    {1: 1, 2: 2},
)


def test_known_completions_shorten_the_next_tier():
    assert hours(raid_ds, state(), "Raid") == approx(50)
    assert hours(raid_ds, state(completions={"Raid": 40}), "Raid") == approx(30)
    # tier 1 owned, 340 clears = 240 towards the 400 for tier 2
    p = state({1}, completions={"Raid": 340})
    assert hours(raid_ds, p, "Raid") == approx(80)
    items = activity_detail(raid_ds, p, "Raid").items
    assert [i.done_towards for i in items] == [100, 240]


def test_reached_count_without_the_slot_still_needs_one():
    assert hours(raid_ds, state(completions={"Raid": 100}), "Raid") == approx(0.5)


def test_typed_progress_wins_and_leaves_sheet_method_alone():
    p = state(completions={"Raid": 40}, progress={("Raid", 1): 90})
    r = compute_activities(raid_ds, p)[0]
    assert r.time_next_hours == approx(5)
    assert r.time_next_sheet_hours == approx(50)
    assert activity_detail(raid_ds, p, "Raid").items[0].done_is_manual


def test_started_needs_a_slot_from_here():
    ds = make_ds(
        [act(1, "Cave", 10, 10, 3), act(2, "Elsewhere", 10, 10, 0)],
        [row(1, 1, 1, 10), row(1, 2, 2, 10), row(1, 3, 3, 10), row(2, 1, 1, 10), row(2, 2, 9, 5)],
        {1: 1, 2: 1, 3: 1, 9: 1},
    )
    assert not compute_activities(ds, state({1}))[0].started  # may have come from Elsewhere
    assert compute_activities(ds, state({2}))[0].started


def test_variants_share_started():
    rows = [row(a, s, i, 10) for a in (1, 2) for s, i in enumerate((1, 2, 3), 1)]
    ds = make_ds([act(1, "Raid 150", 1, 1, 1), act(2, "Raid 300", 1, 1, 1)], rows, {1: 1, 2: 1, 3: 1})
    assert ds.variants(1) == {"Raid 300"}
    assert all(r.started for r in compute_activities(ds, state({1})))


def test_slot_route_includes_locked_tiers():
    o = slot_options(chain_ds, state())[203][0]
    assert o.locked and o.completions == 50 and o.hours == approx(50 / 4 + 2)
    assert not slot_options(chain_ds, state({201, 202}))[203][0].locked


def pick_ds():
    return make_ds(
        [act(1, "Quick", 60, 60, 0), act(2, "Common", 10, 10, 0), act(3, "Rare", 10, 10, 0)],
        [row(1, 1, 1, 30), row(2, 1, 2, 20), row(3, 1, 3, 40)],
        {1: 1, 2: 2, 3: 3},
    )


COMP = {1: 15.0, 2: 80.0, 3: 0.5}


def test_picks_kinds_and_chance():
    p = compute_picks(pick_ds(), state(), 1, COMP)
    assert p["quick"][0].activity == "Quick"
    assert p["quick"][0].chance == approx(1 - (29 / 30) ** 60)
    assert [x.activity for x in p["catchup"]] == ["Common"]
    assert [x.activity for x in p["rare"]] == ["Rare"]
    assert p["rare"][0].kind == "rare" and p["goals"] == []


def test_picks_skip_done_hidden_and_unknown_percentages():
    p = compute_picks(pick_ds(), state({1}), 1, {}, skip=frozenset({"Common"}))
    assert [x.activity for x in p["quick"]] == ["Rare"]
    assert p["catchup"] == [] and p["rare"] == []


def test_expected_slots_grow_with_the_session():
    shop = make_ds(
        [act(1, "Shop", 100, 100, 0), act(2, "Drop", 10, 10, 0)],
        [row(1, s, s, 100, exact=True) for s in (1, 2, 3)] + [row(2, 1, 9, 10)],
        {1: 1, 2: 1, 3: 1, 9: 1},
    )

    def expected(h):
        return {p.activity: p.expected for p in compute_picks(shop, state(), h, {})["quick"]}

    # each shop item costs an hour of points, and the points can only be spent once
    assert [expected(h)["Shop"] for h in (0.5, 1, 2, 9)] == [0, 1, 2, 3]
    assert expected(1)["Drop"] == approx(1 - 0.9**10)
    # tiers: 1, then 9 more, then 40 more, at 4/hour after 2 hours of setup
    chain = compute_picks(chain_ds, state(), 4.5, {})["quick"][0]
    assert chain.expected == 2


def test_goals_listed_quickest_first():
    p = compute_picks(
        pick_ds(), state(), 1, COMP, goal_items=frozenset({3}), goal_activities=frozenset({"Quick"})
    )
    assert [(x.activity, x.any_slot) for x in p["goals"]] == [("Quick", True), ("Rare", False)]


def test_not_recommended_activities_are_not_suggested():
    bad = dataclasses.replace(act(1, "Bad", 60, 60, 0), notes="Not recommended, do Good instead.")
    ds = make_ds([bad, act(2, "Good", 10, 10, 0)], [row(1, 1, 1, 30), row(2, 1, 1, 30)], {1: 1})
    assert [o.activity for o in slot_options(ds, state())[1]] == ["Good", "Bad"]
    p = compute_picks(ds, state(), 1, {1: 60.0}, goal_activities=frozenset({"Bad"}))
    assert [x.activity for x in p["quick"] + p["catchup"]] == ["Good", "Good"]
    assert [x.activity for x in p["goals"]] == ["Bad"]


def test_requirements():
    name = "Killing abyssal sire (on task)"
    assert requirements.unmet(name, {"Slayer": 71}, frozenset()) == ["Slayer 85 (you have 71)"]
    assert requirements.unmet(name, {"Slayer": 85}, frozenset()) == []
    assert requirements.unmet(name, None, frozenset()) == []  # unknown never blocks
    assert requirements.unmet("Killing vorkath", None, frozenset({"Dragon Slayer II"})) == [
        "Quest: Dragon Slayer II"
    ]
    assert requirements.unmet("Something new", {"Slayer": 1}, frozenset()) == []


def test_completions_ignore_unranked():
    kc = {"Clue_easy": 120, "Clue_hard": -1, "Theatre of Blood": 10, "Theatre of Blood Challenge Mode": 5}
    c = requirements.completions(kc)
    assert c["Opening easy caskets"] == 120
    assert "Opening hard caskets" not in c
    assert c["Theater of blood (4 person team)"] == 15


def test_requirement_names_exist_in_full_sheet(full_sheet_path):
    from cla.importer.parse import parse_workbook

    names = {a.name for a in parse_workbook(full_sheet_path.read_bytes()).activities}
    assert set(requirements.load()) <= names
    assert set(requirements.COUNT_SOURCES) <= names
