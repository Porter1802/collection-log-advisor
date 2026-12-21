from fastapi import APIRouter

from cla.api.deps import DatasetDep, ImportDep, SessionDep
from cla.api.schemas import ActivityResultOut, AttemptOut, DatasetOut, RefreshOut
from cla.db import datasets as db_datasets
from cla.db import models
from cla.engine.calc import compute_activities
from cla.engine.model import PlayerState

router = APIRouter(prefix="/api")


@router.get("/dataset", response_model=DatasetOut)
def get_dataset_info(s: SessionDep, imp: ImportDep) -> DatasetOut:
    active = db_datasets.active_dataset(s)
    row = s.get(models.Dataset, active[0]) if active else None
    attempt = db_datasets.latest_attempt(s)
    return DatasetOut(
        version=row.sheet_version if row else None,
        date=row.sheet_date if row else None,
        fetched_at=row.fetched_at if row else None,
        active=row is not None,
        last_attempt=AttemptOut.model_validate(attempt) if attempt else None,
        refreshing=imp.running,
    )


@router.post("/dataset/refresh", status_code=202, response_model=RefreshOut)
def refresh_dataset(imp: ImportDep) -> RefreshOut:
    return RefreshOut(attempt_id=imp.refresh_async())


@router.get("/activities", response_model=list[ActivityResultOut])
def browse_activities(ds: DatasetDep, ironman: bool = False) -> list[ActivityResultOut]:
    results = compute_activities(ds, PlayerState(frozenset(), ironman, {}))
    return [ActivityResultOut.model_validate(r) for r in results]
