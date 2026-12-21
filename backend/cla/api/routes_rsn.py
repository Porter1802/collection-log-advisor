from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from fastapi.responses import JSONResponse

from datetime import datetime, timezone

from cla.api.context import completed_ids, load_player, unavailable
from cla.api.deps import (
    DatasetDep,
    DatasetOptDep,
    RefDep,
    SessionDep,
    SyncDep,
    existing_profile,
    rsn_key,
    touch_profile,
    valid_rsn,
)
from cla.api.schemas import (
    ActivityDetailOut,
    ActivityResultOut,
    ItemOrphanOut,
    KnownRsnOut,
    OrphansOut,
    ProfileOut,
    RateOrphanOut,
    RateOverrideIn,
    SettingsIn,
    SlotRowOut,
    StatsOut,
    SyncStatusOut,
)
from cla.db import profiles
from cla.engine.calc import activity_detail, compute_activities, slot_options
from cla.engine.model import RateOverride
from cla.engine.summary import compute_stats, slot_rows

router = APIRouter(prefix="/api")
# every /api/rsn/{rsn}... route validates the RSN before anything else runs
rsn_router = APIRouter(prefix="/api", dependencies=[Depends(valid_rsn)])


@router.get("/rsns", response_model=list[KnownRsnOut])
def known_rsns(s: SessionDep) -> list[KnownRsnOut]:
    return [KnownRsnOut.model_validate(p) for p in profiles.list_profiles(s)]


@rsn_router.get("/rsn/{rsn}", response_model=ProfileOut)
def get_profile(rsn: str, s: SessionDep, sync: SyncDep, tasks: BackgroundTasks) -> ProfileOut:
    p = touch_profile(s, rsn)
    key = p.rsn_key
    started = sync.needs_sync(key) and sync.try_begin(key) == "started"
    try:
        out = ProfileOut(
            rsn_key=key,
            display_name=p.display_name,
            is_ironman=p.is_ironman,
            sync=SyncStatusOut.model_validate(sync.status(key)),
        )
    except BaseException:
        if started:  # a failed response drops background tasks; free the key ourselves
            sync.release(key)
        raise
    if started:
        tasks.add_task(sync.run, key)
    return out


@rsn_router.post("/rsn/{rsn}/sync", status_code=202)
def sync_now(rsn: str, s: SessionDep, sync: SyncDep, tasks: BackgroundTasks):
    key = touch_profile(s, rsn).rsn_key
    result = sync.try_begin(key)
    if result == "started":
        try:
            out = {"sync": SyncStatusOut.model_validate(sync.status(key))}
        except BaseException:
            sync.release(key)
            raise
        tasks.add_task(sync.run, key)
        return out
    body = {
        "detail": "Sync busy, try again shortly" if result == "busy" else "Sync cooling down",
        "sync": SyncStatusOut.model_validate(sync.status(key)).model_dump(mode="json"),
    }
    return JSONResponse(body, status_code=429)


@rsn_router.get("/rsn/{rsn}/activities", response_model=list[ActivityResultOut])
def rsn_activities(rsn: str, s: SessionDep, ds: DatasetDep) -> list[ActivityResultOut]:
    p = existing_profile(s, rsn)
    results = compute_activities(ds, load_player(s, p.rsn_key, p.is_ironman))
    hidden, blocked = unavailable(s, p.rsn_key, ds)
    goals = profiles.goals(s, p.rsn_key)[1]
    out = []
    for r in results:
        row = ActivityResultOut.model_validate(r)
        row.hidden, row.goal, row.blocked = r.name in hidden, r.name in goals, blocked.get(r.name, [])
        out.append(row)
    return out


@rsn_router.get("/rsn/{rsn}/activities/{activity_name:path}", response_model=ActivityDetailOut)
def rsn_activity(
    rsn: str, activity_name: str, s: SessionDep, ds: DatasetDep, ref: RefDep
) -> ActivityDetailOut:
    p = existing_profile(s, rsn)
    detail = activity_detail(ds, load_player(s, p.rsn_key, p.is_ironman), activity_name)
    if detail is None:
        raise HTTPException(status_code=404, detail="Unknown activity")
    out = ActivityDetailOut.model_validate(detail)
    hidden, blocked = unavailable(s, p.rsn_key, ds)
    goal_items, goal_activities = profiles.goals(s, p.rsn_key)
    out.result.hidden = activity_name in hidden
    out.result.goal = activity_name in goal_activities
    out.result.blocked = blocked.get(activity_name, [])
    for it in out.items:
        it.completion_pct = ref.data.completion.get(it.item_id)
        it.price = ref.data.prices.get(it.item_id)
        it.goal = it.item_id in goal_items
    return out


@rsn_router.get("/rsn/{rsn}/slots", response_model=list[SlotRowOut])
def rsn_slots(rsn: str, s: SessionDep, ds: DatasetDep, ref: RefDep) -> list[SlotRowOut]:
    p = existing_profile(s, rsn)
    key = p.rsn_key
    log = profiles.get_log(s, key)
    dates = profiles.log_dates(log)
    goals = profiles.goals(s, key)[0]
    hidden, blocked = unavailable(s, key, ds)
    # A route the player can and wants to do comes before a quicker one they can't or don't.
    options = {
        i: sorted(opts, key=lambda o: o.activity in blocked or o.activity in hidden)
        for i, opts in slot_options(ds, load_player(s, key, p.is_ironman)).items()
    }
    out = []
    for r in slot_rows(ds, profiles.completed_ids(log), profiles.item_overrides(s, key), options):
        row = SlotRowOut.model_validate(r)
        row.tabs = list(ref.data.tabs.get(r.item_id, ()))
        row.completion_pct = ref.data.completion.get(r.item_id)
        row.price = ref.data.prices.get(r.item_id)
        row.goal = r.item_id in goals
        row.blocked = bool(r.activities) and all(a in blocked or a in hidden for a in r.activities)
        when = dates.get(r.item_id)
        row.obtained_at = datetime.fromtimestamp(when, timezone.utc) if when else None
        out.append(row)
    return out


@rsn_router.get("/rsn/{rsn}/stats", response_model=StatsOut)
def rsn_stats(rsn: str, s: SessionDep, ds: DatasetDep) -> StatsOut:
    key = existing_profile(s, rsn).rsn_key
    return StatsOut.model_validate(compute_stats(ds, completed_ids(s, key)))


@rsn_router.put("/rsn/{rsn}/settings")
def put_settings(rsn: str, body: SettingsIn, s: SessionDep) -> dict:
    key = existing_profile(s, rsn).rsn_key
    profiles.set_ironman(s, key, body.is_ironman)
    s.commit()
    return {"is_ironman": body.is_ironman}


@rsn_router.put("/rsn/{rsn}/overrides/{item_id}", status_code=204)
def put_item_override(rsn: str, item_id: int, s: SessionDep, ds: DatasetDep) -> Response:
    rsn_key(rsn)
    if item_id not in ds.slots:
        raise HTTPException(status_code=404, detail="Unknown item")
    key = existing_profile(s, rsn).rsn_key
    profiles.set_item_override(s, key, item_id, True)
    s.commit()
    return Response(status_code=204)


@rsn_router.delete("/rsn/{rsn}/overrides/{item_id}", status_code=204)
def delete_item_override(rsn: str, item_id: int, s: SessionDep) -> Response:
    key = existing_profile(s, rsn).rsn_key
    profiles.set_item_override(s, key, item_id, False)
    s.commit()
    return Response(status_code=204)


@rsn_router.put("/rsn/{rsn}/rates/{activity_name:path}", status_code=200)
def put_rate_override(
    rsn: str, activity_name: str, body: RateOverrideIn, s: SessionDep, ds: DatasetDep
) -> dict:
    key = rsn_key(rsn)
    delete = body.cph is None and body.extra_hours is None
    known = ds.activity_by_name(activity_name) is not None
    if not known and not (delete and activity_name in profiles.rate_overrides(s, key)):
        raise HTTPException(status_code=404, detail="Unknown activity")
    existing_profile(s, rsn)
    if delete:
        profiles.set_rate_override(s, key, activity_name, None)
    else:
        profiles.set_rate_override(
            s, key, activity_name, RateOverride(body.cph, body.extra_hours)
        )
    s.commit()
    return {"activity_name": activity_name, "cph": body.cph, "extra_hours": body.extra_hours}


@rsn_router.delete("/rsn/{rsn}/rates/{activity_name:path}", status_code=204)
def delete_rate_override(rsn: str, activity_name: str, s: SessionDep, request_ds: DatasetOptDep) -> Response:
    key = existing_profile(s, rsn).rsn_key
    has_override = activity_name in profiles.rate_overrides(s, key)
    known = request_ds is not None and request_ds.activity_by_name(activity_name) is not None
    if not (has_override or known):
        raise HTTPException(status_code=404, detail="Unknown activity")
    profiles.set_rate_override(s, key, activity_name, None)
    s.commit()
    return Response(status_code=204)


@rsn_router.get("/rsn/{rsn}/orphans", response_model=OrphansOut)
def rsn_orphans(rsn: str, s: SessionDep, ds: DatasetDep) -> OrphansOut:
    key = existing_profile(s, rsn).rsn_key
    rates = [
        RateOrphanOut(activity_name=n, cph=o.cph, extra_hours=o.extra_hours)
        for n, o in sorted(profiles.rate_overrides(s, key).items())
        if ds.activity_by_name(n) is None
    ]
    items = [
        ItemOrphanOut(item_id=i)
        for i in sorted(profiles.item_overrides(s, key))
        if i not in ds.slots
    ]
    return OrphansOut(rates=rates, items=items)
