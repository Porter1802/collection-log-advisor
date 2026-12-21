"""Per-activity calculation: improved method and the sheet's method."""

from cla.engine.model import (
    Activity,
    ActivityDetail,
    ActivityResult,
    Dataset,
    ItemDetail,
    MapRow,
    PlayerState,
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


def _pick_smallest(rows: list[MapRow]) -> MapRow:
    return min(rows, key=lambda r: (r.drop_rate, r.item_id))


def _evaluate(
    activity: Activity, rows: tuple[MapRow, ...], ds: Dataset, player: PlayerState
) -> tuple[ActivityResult, list[bool]]:
    ov = player.rate_overrides.get(activity.name)
    default_cph = _default_cph(activity, player)
    cph = ov.cph if ov is not None and ov.cph is not None else default_cph
    extra = ov.extra_hours if ov is not None and ov.extra_hours is not None else activity.extra_hours
    completed = player.completed

    flags = _active_flags(rows, completed)
    active = [r for r, f in zip(rows, flags) if f]
    all_ids = {r.item_id for r in rows}
    left_ids = all_ids - completed
    started = any(r.item_id in completed for r in rows)
    done = not left_ids

    time_next: float | None = None
    time_sheet: float | None = None
    fastest: int | None = None
    if not done and cph:
        extra_eff = 0.0 if started else extra
        # Rows with K == 0 are free: available immediately, treated as exact.
        free = [r for r in active if r.drop_rate == 0]
        paid = [r for r in active if r.drop_rate != 0]
        neither = [r for r in paid if r.category == "neither"]
        indep = [r for r in paid if r.category == "independent"]
        exact = free + [r for r in paid if r.category in ("exact", "exact_independent")]

        # Improved method
        random_rows = neither + indep
        t_rand: float | None = None
        if random_rows:
            s = min(1.0, sum(_prob(r) for r in neither))
            prod = 1.0
            for r in indep:
                prod *= 1 - _prob(r)
            p = 1 - (1 - s) * prod
            if p > 0:
                t_rand = (1 / p) / cph + extra_eff
        t_exact: float | None = None
        exact_pick = _pick_smallest(exact) if exact else None
        if exact_pick is not None:
            t_exact = exact_pick.drop_rate / cph + extra_eff
        if t_exact is not None and (t_rand is None or t_exact <= t_rand):
            time_next, fastest = t_exact, exact_pick.item_id  # type: ignore[union-attr]
        elif t_rand is not None:
            time_next, fastest = t_rand, _pick_smallest(random_rows).item_id

        # Sheet method
        terms: list[float] = []
        if neither:
            terms.append(1 / sum(_prob(r) for r in neither))
        for group in (indep, [r for r in exact if r.category != "exact_independent"],
                      [r for r in exact if r.category == "exact_independent"]):
            if group:
                terms.append(min(r.drop_rate for r in group))
        if terms:
            time_sheet = min(terms) / cph + extra

    easiest: int | None = None
    difficulty: int | None = None
    if active:
        difficulty = min(ds.slots[r.item_id].difficulty for r in active)
        easiest = min(r.item_id for r in active if ds.slots[r.item_id].difficulty == difficulty)

    total = len(all_ids)
    left = len(left_ids)

    def slot_name(item_id: int | None) -> str | None:
        return ds.slots[item_id].name if item_id is not None else None

    result = ActivityResult(
        idx=activity.idx,
        name=activity.name,
        cph=cph,
        extra_hours=extra,
        cph_is_custom=ov is not None and ov.cph is not None,
        extra_is_custom=ov is not None and ov.extra_hours is not None,
        started=started,
        done=done,
        time_next_hours=time_next,
        time_next_sheet_hours=time_sheet,
        fastest_item_id=fastest,
        fastest_slot=slot_name(fastest),
        easiest_item_id=easiest,
        easiest_slot=slot_name(easiest),
        difficulty=difficulty,
        slots_left=left,
        slots_total=total,
        pct_complete=1 - left / total if total else 1.0,
        tags=activity.tags,
    )
    return result, flags


def _default_cph(activity: Activity, player: PlayerState) -> float | None:
    if player.ironman and activity.cph_iron is not None:
        return activity.cph_iron
    return activity.cph_main


def compute_activities(ds: Dataset, player: PlayerState) -> list[ActivityResult]:
    return [_evaluate(a, ds.rows_for(a.idx), ds, player)[0] for a in ds.activities]


def activity_detail(ds: Dataset, player: PlayerState, name: str) -> ActivityDetail | None:
    activity = ds.activity_by_name(name)
    if activity is None:
        return None
    rows = ds.rows_for(activity.idx)
    result, flags = _evaluate(activity, rows, ds, player)
    items = []
    for r, is_active in zip(rows, flags):
        slot = ds.slots[r.item_id]
        state = "completed" if r.item_id in player.completed else ("active" if is_active else "locked")
        items.append(
            ItemDetail(
                item_id=r.item_id,
                name=slot.name,
                category=r.category,
                k=r.drop_rate,
                difficulty=slot.difficulty,
                state=state,
                requires_previous=r.requires_previous,
            )
        )
    return ActivityDetail(
        result=result,
        items=tuple(items),
        default_cph=_default_cph(activity, player),
        default_extra_hours=activity.extra_hours,
        notes=activity.notes,
        source=activity.source,
    )
