"""Tonight's picks: a few things worth doing in a session of a given length.

Three kinds, each a ranked list so the page can reroll without asking again:
- quick:   most new slots expected in the session
- catchup: slots most players have and you don't, weighted by how likely you are to get them
- rare:    slots few players have that you could still realistically land
plus the player's own goals.
"""

from collections.abc import Mapping
from typing import Literal

from cla.engine.calc import (
    _setup,
    compute_activities,
    expected_slots,
    session_chance,
    slot_options,
)
from cla.engine.model import Dataset, Pick, PlayerState, SlotOption

PER_KIND = 12
CATCHUP_MIN_PCT = 20.0
RARE_MAX_PCT = 10.0


def item_chance(o: SlotOption, cph: float | None, extra: float, hours: float) -> tuple[float, float]:
    """(chance of this slot in the session, share of the expected work done in the session)."""
    if not cph or o.hours is None:
        return 0.0, 0.0
    n = (hours - extra) * cph
    if n <= 0:
        return 0.0, 0.0
    share = min(1.0, n / o.completions) if o.completions else 1.0
    if o.fixed:
        return (1.0 if o.completions <= n else 0.0), share
    return 1 - (1 - min(1.0, 1 / o.completions)) ** n, share


def compute_picks(
    ds: Dataset,
    player: PlayerState,
    hours: float,
    completion: Mapping[int, float],
    skip: frozenset[str] = frozenset(),
    goal_items: frozenset[int] = frozenset(),
    goal_activities: frozenset[str] = frozenset(),
) -> dict[str, list[Pick]]:
    """`skip`: activities the player hid or can't do yet.

    Activities the sheet advises against are only shown if the player pinned them.
    """
    notes = {a.name: a.notes for a in ds.activities}
    discouraged = {a.name for a in ds.activities if a.discouraged}
    evals = {a.name: _setup(a, ds, player) for a in ds.activities if a.name not in skip}
    results = {r.name: r for r in compute_activities(ds, player) if r.name in evals and not r.done}

    def from_activity(kind: Literal["quick", "goal"], name: str) -> Pick | None:
        r, e = results[name], evals[name]
        if r.time_next_hours is None or r.fastest_item_id is None:
            return None
        return Pick(
            kind=kind,
            activity=name,
            item_id=r.fastest_item_id,
            item_name=r.fastest_slot or "",
            hours=r.time_next_hours,
            chance=session_chance(e, hours),
            share=min(1.0, hours / r.time_next_hours) if r.time_next_hours > 0 else 1.0,
            any_slot=True,
            completion_pct=completion.get(r.fastest_item_id),
            slots_left=r.slots_left,
            note=notes[name],
            expected=expected_slots(e, player, hours),
        )

    def from_option(kind: Literal["catchup", "rare", "goal"], o: SlotOption) -> Pick:
        e = evals[o.activity]
        chance, share = item_chance(o, e.cph, e.extra_eff, hours)
        return Pick(
            kind=kind,
            activity=o.activity,
            item_id=o.item_id,
            item_name=ds.slots[o.item_id].name,
            hours=o.hours or 0.0,
            chance=chance,
            share=share,
            any_slot=False,
            completion_pct=completion.get(o.item_id),
            slots_left=results[o.activity].slots_left,
            note=notes[o.activity],
            expected=expected_slots(e, player, hours),
        )

    best: list[SlotOption] = []
    for opts in slot_options(ds, player).values():
        usable = [o for o in opts if o.activity in results and o.hours is not None]
        if usable:
            best.append(usable[0])
    open_now = [
        from_option("catchup", o) for o in best if not o.locked and o.activity not in discouraged
    ]

    def weight(p: Pick) -> float:
        return p.chance or p.share * 0.5  # part-way to a fixed count beats nothing

    quick = [
        p for n in results if n not in discouraged and (p := from_activity("quick", n))
    ]
    quick.sort(key=lambda p: (-round(p.expected, 2), p.hours, p.activity))

    catchup = [p for p in open_now if (p.completion_pct or 0) >= CATCHUP_MIN_PCT]
    catchup.sort(key=lambda p: (-weight(p) * (p.completion_pct or 0), p.hours, p.item_id))

    rare = [
        p for p in open_now if p.completion_pct is not None and p.completion_pct < RARE_MAX_PCT
    ]
    rare.sort(key=lambda p: (-weight(p) / (p.completion_pct + 0.5), p.hours, p.item_id))  # type: ignore[operator]

    goals = [from_option("goal", o) for o in best if o.item_id in goal_items]
    goals += [p for n in goal_activities if n in results and (p := from_activity("goal", n))]
    goals.sort(key=lambda p: (p.hours, p.activity))

    return {
        "quick": _spread(ds, quick),
        "catchup": _spread(ds, catchup),
        "rare": [Pick(**{**_fields(p), "kind": "rare"}) for p in _spread(ds, rare)],
        "goals": goals,
    }


def _fields(p: Pick) -> dict:
    return {f: getattr(p, f) for f in Pick.__dataclass_fields__}


def _spread(ds: Dataset, ranked: list[Pick]) -> list[Pick]:
    """Best pick per activity, skipping variants of one already listed (raid sizes, invocations)."""
    out: list[Pick] = []
    used: set[str] = set()
    for p in ranked:
        if p.activity in used:
            continue
        out.append(p)
        activity = ds.activity_by_name(p.activity)
        used |= {p.activity} | (ds.variants(activity.idx) if activity else frozenset())
        if len(out) == PER_KIND:
            break
    return out
