"""Picks, goals, hidden activities, progress, quests, drops, comparison, icons."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse, RedirectResponse

from cla import requirements
from cla.api.context import completed_ids, load_player, unavailable
from cla.api.deps import DatasetDep, RefDep, SessionDep, existing_profile, rsn_key, valid_rsn
from cla.api.schemas import (
    CompareOut,
    CompareSlotOut,
    DropOut,
    DropsOut,
    HiddenOut,
    MonthOut,
    PicksOut,
    ProgressIn,
    QuestsIn,
    QuestsOut,
    ReferenceOut,
)
from cla.db import models, profiles
from cla.engine.calc import slot_options
from cla.engine.picks import compute_picks

router = APIRouter(prefix="/api")
rsn_router = APIRouter(prefix="/api", dependencies=[Depends(valid_rsn)])

ICON_CACHE = {"Cache-Control": "public, max-age=2592000"}
RECENT_DROPS = 60


@router.get("/reference", response_model=ReferenceOut)
def reference_status(ref: RefDep) -> ReferenceOut:
    d = ref.data
    return ReferenceOut(
        completion_count=len(d.completion),
        completion_updated_at=d.completion_updated_at,
        wiki_fetched_at=d.wiki_fetched_at,
        prices_fetched_at=d.prices_fetched_at,
        errors=dict(ref.errors),
    )


@router.get("/icon/{item_id}", include_in_schema=False)
def icon(item_id: int, ds: DatasetDep, ref: RefDep) -> Response:
    if item_id not in ds.slots:
        raise HTTPException(status_code=404, detail="Unknown item")
    path = ref.icon_path(item_id)
    if path.is_file():
        return FileResponse(path, media_type="image/png", headers=ICON_CACHE)
    if not ref.enabled:
        raise HTTPException(status_code=404, detail="No icon")
    # not saved yet (first run): let the browser fetch this one from the source
    return RedirectResponse(ref.icon_source(item_id), status_code=302)


@rsn_router.get("/rsn/{rsn}/picks", response_model=PicksOut)
def picks(
    rsn: str,
    s: SessionDep,
    ds: DatasetDep,
    ref: RefDep,
    hours: Annotated[float, Query(gt=0, le=24)] = 1.0,
) -> PicksOut:
    p = existing_profile(s, rsn)
    hidden, blocked = unavailable(s, p.rsn_key, ds)
    items, activities = profiles.goals(s, p.rsn_key)
    out = compute_picks(
        ds,
        load_player(s, p.rsn_key, p.is_ironman),
        hours,
        ref.data.completion,
        skip=hidden | frozenset(blocked),
        goal_items=items,
        goal_activities=activities,
    )
    return PicksOut(hours=hours, has_completion=bool(ref.data.completion), **out)


@rsn_router.put("/rsn/{rsn}/goals/{kind}/{ref_id:path}", status_code=204)
def put_goal(
    rsn: str, kind: Literal["slot", "activity"], ref_id: str, s: SessionDep, ds: DatasetDep
) -> Response:
    known = (
        ref_id.isascii() and ref_id.isdigit() and int(ref_id) in ds.slots
        if kind == "slot"
        else ds.activity_by_name(ref_id) is not None
    )
    if not known:
        raise HTTPException(status_code=404, detail=f"Unknown {kind}")
    key = existing_profile(s, rsn).rsn_key
    profiles.set_goal(s, key, kind, str(int(ref_id)) if kind == "slot" else ref_id, True)
    s.commit()
    return Response(status_code=204)


@rsn_router.delete("/rsn/{rsn}/goals/{kind}/{ref_id:path}", status_code=204)
def delete_goal(
    rsn: str, kind: Literal["slot", "activity"], ref_id: str, s: SessionDep
) -> Response:
    profiles.set_goal(s, existing_profile(s, rsn).rsn_key, kind, ref_id, False)
    s.commit()
    return Response(status_code=204)


@rsn_router.get("/rsn/{rsn}/hidden", response_model=HiddenOut)
def get_hidden(rsn: str, s: SessionDep, ds: DatasetDep) -> HiddenOut:
    hidden, blocked = unavailable(s, existing_profile(s, rsn).rsn_key, ds)
    return HiddenOut(hidden=sorted(hidden), blocked=blocked)


@rsn_router.put("/rsn/{rsn}/hidden/{activity_name:path}", status_code=204)
def put_hidden(rsn: str, activity_name: str, s: SessionDep, ds: DatasetDep) -> Response:
    if ds.activity_by_name(activity_name) is None:
        raise HTTPException(status_code=404, detail="Unknown activity")
    profiles.set_hidden(s, existing_profile(s, rsn).rsn_key, activity_name, True)
    s.commit()
    return Response(status_code=204)


@rsn_router.delete("/rsn/{rsn}/hidden/{activity_name:path}", status_code=204)
def delete_hidden(rsn: str, activity_name: str, s: SessionDep) -> Response:
    profiles.set_hidden(s, existing_profile(s, rsn).rsn_key, activity_name, False)
    s.commit()
    return Response(status_code=204)


@rsn_router.put("/rsn/{rsn}/progress", status_code=204)
def put_progress(rsn: str, body: ProgressIn, s: SessionDep, ds: DatasetDep) -> Response:
    a = ds.activity_by_name(body.activity)
    if a is None or not any(r.item_id == body.item_id for r in ds.rows_for(a.idx)):
        raise HTTPException(status_code=404, detail="That activity doesn't have that slot")
    key = existing_profile(s, rsn).rsn_key
    profiles.set_item_progress(s, key, body.activity, body.item_id, body.done)
    s.commit()
    return Response(status_code=204)


@rsn_router.get("/rsn/{rsn}/quests", response_model=QuestsOut)
def get_quests(rsn: str, s: SessionDep) -> QuestsOut:
    key = existing_profile(s, rsn).rsn_key
    return QuestsOut(
        quests=requirements.gating_quests(), missing=sorted(profiles.missing_quests(s, key))
    )


@rsn_router.put("/rsn/{rsn}/quests", status_code=204)
def put_quests(rsn: str, body: QuestsIn, s: SessionDep) -> Response:
    wanted = set(body.missing)
    if not wanted <= set(requirements.gating_quests()):
        raise HTTPException(status_code=422, detail="Unknown quest")
    profiles.set_missing_quests(s, existing_profile(s, rsn).rsn_key, wanted)
    s.commit()
    return Response(status_code=204)


@rsn_router.get("/rsn/{rsn}/drops", response_model=DropsOut)
def drops(rsn: str, s: SessionDep, ds: DatasetDep, ref: RefDep) -> DropsOut:
    """New slots over time.

    Everything Temple found on the very first sync carries that sync's date, not the real one,
    so the earliest date is left out.
    """
    dates = profiles.log_dates(profiles.get_log(s, existing_profile(s, rsn).rsn_key))
    first = min(dates.values(), default=None)
    known = sorted(
        ((when, i) for i, when in dates.items() if i in ds.slots and when != first), reverse=True
    )
    now = datetime.now(timezone.utc)

    def since(days: int) -> int:
        cut = (now - timedelta(days=days)).timestamp()
        return sum(when >= cut for when, _ in known)

    months = Counter(datetime.fromtimestamp(w, timezone.utc).strftime("%Y-%m") for w, _ in known)
    y, m = now.year, now.month
    last12: list[str] = []
    for _ in range(12):
        last12.append(f"{y}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return DropsOut(
        tracked_since=datetime.fromtimestamp(first, timezone.utc) if first else None,
        week=since(7),
        month=since(30),
        year=since(365),
        months=[MonthOut(month=k, count=months[k]) for k in reversed(last12)],
        recent=[
            DropOut(
                item_id=i,
                name=ds.slots[i].name,
                at=datetime.fromtimestamp(when, timezone.utc),
                completion_pct=ref.data.completion.get(i),
            )
            for when, i in known[:RECENT_DROPS]
        ],
    )


@rsn_router.get("/rsn/{rsn}/compare/{other}", response_model=CompareOut)
def compare(rsn: str, other: str, s: SessionDep, ds: DatasetDep, ref: RefDep) -> CompareOut:
    me = existing_profile(s, rsn)
    them = s.get(models.Profile, rsn_key(other))
    if them is None or profiles.get_log(s, them.rsn_key) is None:
        raise HTTPException(status_code=404, detail="No log for that player yet")
    mine = completed_ids(s, me.rsn_key) & ds.slots.keys()
    theirs = completed_ids(s, them.rsn_key) & ds.slots.keys()

    def rows(ids, player) -> list[CompareSlotOut]:
        opts = slot_options(ds, player)
        out = []
        for i in ids:
            o = opts[i][0] if opts.get(i) else None
            out.append(
                CompareSlotOut(
                    item_id=i,
                    name=ds.slots[i].name,
                    hours=o.hours if o else None,
                    activity=o.activity if o else None,
                    completion_pct=ref.data.completion.get(i),
                )
            )
        return sorted(out, key=lambda r: (r.hours is None, r.hours or 0, r.name))

    return CompareOut(
        me=me.display_name,
        them=them.display_name,
        my_total=len(mine),
        their_total=len(theirs),
        both=len(mine & theirs),
        total=len(ds.slots),
        only_them=rows(theirs - mine, load_player(s, me.rsn_key, me.is_ironman)),
        only_me=rows(mine - theirs, load_player(s, them.rsn_key, them.is_ironman)),
    )
