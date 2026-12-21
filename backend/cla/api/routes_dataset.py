from datetime import timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from cla.api.deps import DatasetDep, ImportDep, SessionDep
from cla.api.schemas import ActivityResultOut, AttemptOut, DatasetOut, RefreshOut
from cla.db import datasets as db_datasets
from cla.db import models
from cla.db.models import utcnow
from cla.engine.calc import compute_activities
from cla.engine.model import PlayerState

router = APIRouter(prefix="/api")


@router.get("/dataset", response_model=DatasetOut)
def get_dataset_info(request: Request, s: SessionDep, imp: ImportDep) -> DatasetOut:
    active = db_datasets.active_dataset(s)
    row = s.get(models.Dataset, active[0]) if active else None
    attempt = db_datasets.latest_attempt(s)
    return DatasetOut(
        dataset_id=row.id if row else None,
        sheet_id=request.app.state.settings.sheet_id,
        version=row.sheet_version if row else None,
        date=row.sheet_date if row else None,
        fetched_at=row.fetched_at if row else None,
        active=row is not None,
        last_attempt=AttemptOut.model_validate(attempt) if attempt else None,
        refreshing=imp.running,
    )


@router.post("/dataset/refresh", status_code=202, response_model=RefreshOut)
def refresh_dataset(request: Request, s: SessionDep, imp: ImportDep):
    if not imp.running:
        last = db_datasets.latest_attempt(s)
        cfg = request.app.state.settings
        # a failed last attempt may be retried sooner, so first-run recovery isn't blocked
        gap = cfg.refresh_retry_interval_seconds if last is not None and last.ok is False else cfg.refresh_min_interval_seconds
        min_gap = timedelta(seconds=gap)
        if last is not None and utcnow() - last.started_at < min_gap:
            return JSONResponse(
                {
                    "detail": "Refresh cooling down",
                    "last_attempt": AttemptOut.model_validate(last).model_dump(mode="json"),
                },
                status_code=429,
            )
    return RefreshOut(attempt_id=imp.refresh_async())


@router.get("/activities", response_model=list[ActivityResultOut])
def browse_activities(ds: DatasetDep, ironman: bool = False) -> list[ActivityResultOut]:
    results = compute_activities(ds, PlayerState(frozenset(), ironman, {}))
    return [ActivityResultOut.model_validate(r) for r in results]
