"""Per-activity and per-slot calculation: improved method and the sheet's method."""

from dataclasses import dataclass

from cla.engine.model import (
    Activity,
    ActivityDetail,
    ActivityResult,
    Dataset,
    ItemDetail,
    MapRow,
    PlayerState,
    SlotOption,
)


def _active_flags(rows: tuple[MapRow, ...], completed: frozenset[int]) -> list[bool]:
    flags: list[bool] = []
    for i, r in enumerate(rows):
        if r.item_id in completed:
            flags.append(False)
            continue
        prev_ok = i == 0 or not r.requires_previous or rows[i - 1].item_id in completed
        flags.append(prev_ok)
    return flags


def _prob(r: MapRow) -> float:
    return min(1.0, 1 / r.drop_rate)


def _is_fixed(r: MapRow) -> bool:
    """Needs a set number of completions (K = 0 rows are free: available immediately)."""
    return r.exact or r.drop_rate == 0


def _done_towards(
    activity: Activity, rows: tuple[MapRow, ...], player: PlayerState
) -> list[float]:
    """Completions already done towards each fixed row, on top of the previous tier.

    A value the player typed in wins. Otherwise a known completion count (Temple) is
    spread over the activity's tier chain: 340 clears = 100 for tier 1, 240 towards tier 2.
    """
    kc = player.completions.get(activity.name)
    chained = {
        j
        for i, r in enumerate(rows)
        if i > 0 and r.requires_previous and _is_fixed(r) and _is_fixed(rows[i - 1])
        for j in (i - 1, i)
    }
    out: list[float] = []
    before = 0.0
    for i, r in enumerate(rows):
        done = 0.0
        if i in chained:
            if not (r.requires_previous and i - 1 in chained):
                before = 0.0
            if kc is not None:
                done = min(max(kc - before, 0.0), r.drop_rate)
            before += r.drop_rate
        manual = player.progress.get((activity.name, r.item_id))
        if manual is not None and _is_fixed(r):
            done = min(manual, r.drop_rate)
        out.append(done)
    return out


def _remaining(r: MapRow, done: float) -> float:
    """Completions left on a fixed row. A reached count with no slot yet still needs one more."""
    if r.drop_rate == 0:
        return 0.0
    return max(r.drop_rate - done, min(1.0, r.drop_rate))


@dataclass(frozen=True, slots=True)
class _Eval:
    """Everything about one activity for one player that more than one output needs."""

    activity: Activity
    rows: tuple[MapRow, ...]
    flags: list[bool]
    done_towards: list[float]
    cph: float | None
    extra: float
    extra_eff: float
    started: bool
    done: bool
    chance: float  # chance of any new random slot per completion
    fixed: tuple[float, int] | None  # (completions left, row index) of the nearest fixed slot

    def hours(self, completions: float) -> float | None:
        return completions / self.cph + self.extra_eff if self.cph else None


def _default_cph(activity: Activity, player: PlayerState) -> float | None:
    if player.ironman and activity.cph_iron is not None:
        return activity.cph_iron
    return activity.cph_main


def _setup(activity: Activity, ds: Dataset, player: PlayerState) -> _Eval:
    rows = ds.rows_for(activity.idx)
    ov = player.rate_overrides.get(activity.name)
    cph = ov.cph if ov is not None and ov.cph is not None else _default_cph(activity, player)
    extra = ov.extra_hours if ov is not None and ov.extra_hours is not None else activity.extra_hours
    flags = _active_flags(rows, player.completed)
    done_towards = _done_towards(activity, rows, player)
    # Owning a slot only proves this activity was started if it can't have come from elsewhere.
    started = bool(ds.proof_items(activity.idx) & player.completed)

    active = [(i, r) for i, r in enumerate(rows) if flags[i]]
    random_rows = [r for _, r in active if not _is_fixed(r)]
    s = min(1.0, sum(_prob(r) for r in random_rows if not r.independent))
    prod = 1.0
    for r in random_rows:
        if r.independent:
            prod *= 1 - _prob(r)
    fixed = [(_remaining(r, done_towards[i]), r.item_id, i) for i, r in active if _is_fixed(r)]
    nearest = min(fixed) if fixed else None
    return _Eval(
        activity=activity,
        rows=rows,
        flags=flags,
        done_towards=done_towards,
        cph=cph or None,
        extra=extra,
        extra_eff=0.0 if started else extra,
        started=started,
        done=all(r.item_id in player.completed for r in rows),
        chance=1 - (1 - s) * prod if random_rows else 0.0,
        fixed=(nearest[0], nearest[2]) if nearest else None,
    )


def _sheet_hours(e: _Eval) -> float | None:
    """The sheet's own method, unchanged: ignores progress and always adds the extra time."""
    if e.done or not e.cph:
        return None
    active = [r for r, f in zip(e.rows, e.flags) if f]
    fixed = [r for r in active if _is_fixed(r)]
    paid = [r for r in active if not _is_fixed(r)]
    terms: list[float] = []
    neither = [r for r in paid if not r.independent]
    if neither:
        terms.append(1 / sum(_prob(r) for r in neither))
    for group in (
        [r for r in paid if r.independent],
        [r for r in fixed if r.category != "exact_independent"],
        [r for r in fixed if r.category == "exact_independent"],
    ):
        if group:
            terms.append(min(r.drop_rate for r in group))
    return min(terms) / e.cph + e.extra if terms else None


def _result(e: _Eval, ds: Dataset, player: PlayerState) -> ActivityResult:
    active = [r for r, f in zip(e.rows, e.flags) if f]
    time_next: float | None = None
    fastest: int | None = None
    if not e.done and e.cph:
        t_rand = e.hours(1 / e.chance) if e.chance > 0 else None
        t_fixed = e.hours(e.fixed[0]) if e.fixed else None
        if t_fixed is not None and (t_rand is None or t_fixed <= t_rand):
            time_next, fastest = t_fixed, e.rows[e.fixed[1]].item_id  # type: ignore[index]
        elif t_rand is not None:
            time_next = t_rand
            fastest = min(
                (r for r in active if not _is_fixed(r)), key=lambda r: (r.drop_rate, r.item_id)
            ).item_id

    easiest: int | None = None
    difficulty: int | None = None
    if active:
        difficulty = min(ds.slots[r.item_id].difficulty for r in active)
        easiest = min(r.item_id for r in active if ds.slots[r.item_id].difficulty == difficulty)

    all_ids = {r.item_id for r in e.rows}
    total = len(all_ids)
    left = len(all_ids - player.completed)
    ov = player.rate_overrides.get(e.activity.name)

    def slot_name(item_id: int | None) -> str | None:
        return ds.slots[item_id].name if item_id is not None else None

    return ActivityResult(
        idx=e.activity.idx,
        name=e.activity.name,
        cph=e.cph,
        extra_hours=e.extra,
        cph_is_custom=ov is not None and ov.cph is not None,
        extra_is_custom=ov is not None and ov.extra_hours is not None,
        started=e.started,
        done=e.done,
        time_next_hours=time_next,
        time_next_sheet_hours=_sheet_hours(e),
        fastest_item_id=fastest,
        fastest_slot=slot_name(fastest),
        easiest_item_id=easiest,
        easiest_slot=slot_name(easiest),
        difficulty=difficulty,
        slots_left=left,
        slots_total=total,
        pct_complete=1 - left / total if total else 1.0,
        tags=e.activity.tags,
    )


def compute_activities(ds: Dataset, player: PlayerState) -> list[ActivityResult]:
    return [_result(_setup(a, ds, player), ds, player) for a in ds.activities]


def activity_detail(ds: Dataset, player: PlayerState, name: str) -> ActivityDetail | None:
    activity = ds.activity_by_name(name)
    if activity is None:
        return None
    e = _setup(activity, ds, player)
    items = []
    for i, r in enumerate(e.rows):
        slot = ds.slots[r.item_id]
        state = "completed" if r.item_id in player.completed else ("active" if e.flags[i] else "locked")
        items.append(
            ItemDetail(
                item_id=r.item_id,
                name=slot.name,
                category=r.category,
                k=r.drop_rate,
                difficulty=slot.difficulty,
                state=state,
                requires_previous=r.requires_previous,
                done_towards=e.done_towards[i],
                done_is_manual=_is_fixed(r) and (name, r.item_id) in player.progress,
            )
        )
    return ActivityDetail(
        result=_result(e, ds, player),
        items=tuple(items),
        default_cph=_default_cph(activity, player),
        default_extra_hours=activity.extra_hours,
        notes=activity.notes,
        source=activity.source,
    )


def session_chance(e: _Eval, hours: float) -> float:
    """Chance of at least one new slot from this activity in a session of `hours`."""
    if e.done or not e.cph:
        return 0.0
    n = (hours - e.extra_eff) * e.cph
    if e.fixed is not None and e.fixed[0] <= n:
        return 1.0
    return 1 - (1 - e.chance) ** n if n > 0 else 0.0


def expected_slots(e: _Eval, player: PlayerState, hours: float) -> float:
    """How many new slots a session of `hours` should give on average.

    Fixed counts share one budget, cheapest first, because most are shop prices paid from the
    same points. Random drops all roll on every completion.
    """
    if e.done or not e.cph:
        return 0.0
    n = (hours - e.extra_eff) * e.cph
    if n <= 0:
        return 0.0
    chances: dict[int, float] = {}
    budget = n
    for o in sorted(_options(e, player), key=lambda o: o.completions):
        if o.fixed:
            own = o.completions - o.before
            if o.before <= n and own <= budget:
                budget -= own
                chances[o.item_id] = 1.0
        elif not o.locked:
            p = 1 - (1 - min(1.0, 1 / o.completions)) ** n
            chances[o.item_id] = max(p, chances.get(o.item_id, 0.0))
    return sum(chances.values())


def _options(e: _Eval, player: PlayerState) -> list[SlotOption]:
    """One option per outstanding row, counting any locked tiers in front of it."""
    out = []
    for i, r in enumerate(e.rows):
        if r.item_id in player.completed:
            continue
        need, own, j = 0.0, 0.0, i
        while True:
            row = e.rows[j]
            if row.item_id not in player.completed:
                step = _remaining(row, e.done_towards[j]) if _is_fixed(row) else 1 / _prob(row)
                need += step
                own = step if j == i else own
            if j == 0 or not row.requires_previous or e.rows[j - 1].item_id in player.completed:
                break
            j -= 1
        out.append(
            SlotOption(
                item_id=r.item_id,
                activity=e.activity.name,
                activity_idx=e.activity.idx,
                hours=e.hours(need),
                completions=need,
                before=need - own,
                fixed=_is_fixed(r),
                locked=not e.flags[i],
            )
        )
    return out


def slot_options(ds: Dataset, player: PlayerState) -> dict[int, list[SlotOption]]:
    """Every way to get each outstanding slot, quickest first.

    Routes the sheet advises against, then routes with no known time, go last.
    """
    discouraged = {a.name for a in ds.activities if a.discouraged}
    out: dict[int, list[SlotOption]] = {}
    for a in ds.activities:
        for o in _options(_setup(a, ds, player), player):
            out.setdefault(o.item_id, []).append(o)
    for opts in out.values():
        opts.sort(
            key=lambda o: (
                o.hours is None,
                o.activity in discouraged,
                o.hours or 0.0,
                o.activity_idx,
            )
        )
    return out
