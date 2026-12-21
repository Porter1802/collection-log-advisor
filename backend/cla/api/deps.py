import dataclasses
import threading
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cla.db import datasets as db_datasets
from cla.db import models, profiles
from cla.engine.model import Dataset
from cla.importer.service import ImportService
from cla.reference import ReferenceService
from cla.rsn import RSN_RULE, RSN_VALID, normalize_rsn
from cla.temple.service import SyncService


class NoDatasetError(Exception):
    """Raised by computed routes while no dataset has been imported."""


class DatasetCache:
    """Holds the active dataset in memory; reloads when the active id changes."""

    def __init__(self, session_factory, reference: ReferenceService | None = None) -> None:
        self._sf = session_factory
        self._ref = reference
        self._lock = threading.Lock()
        self._loaded: tuple[int, str, int] | None = None
        self._ds: Dataset | None = None

    def invalidate(self) -> None:
        with self._lock:
            self._loaded = None
            self._ds = None

    def get(self) -> Dataset | None:
        with self._lock:
            with self._sf() as s:
                active = db_datasets.active_dataset(s)
                if active is None:
                    self._loaded = self._ds = None
                    return None
                ref = self._ref.data if self._ref is not None else None
                want = (*active, ref.version if ref else 0)
                if self._ds is None or self._loaded != want:
                    ds = db_datasets.load_dataset(s, active[0])
                    if ref and ref.names:
                        # The sheet has some names on the wrong item id (e.g. bronze trimmed
                        # pieces); the wiki's are keyed by the game's own ids.
                        ds = dataclasses.replace(
                            ds,
                            slots={
                                i: dataclasses.replace(sl, name=ref.names.get(i, sl.name))
                                for i, sl in ds.slots.items()
                            },
                        )
                    self._ds = ds
                    self._loaded = want
                return self._ds


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as s:
        yield s


def get_dataset_opt(request: Request) -> Dataset | None:
    return request.app.state.cache.get()


def get_dataset(ds: Annotated[Dataset | None, Depends(get_dataset_opt)]) -> Dataset:
    if ds is None:
        raise NoDatasetError
    return ds


def get_import_service(request: Request) -> ImportService:
    return request.app.state.import_service


def get_sync_service(request: Request) -> SyncService:
    return request.app.state.sync_service


def get_reference(request: Request) -> ReferenceService:
    return request.app.state.reference


SessionDep = Annotated[Session, Depends(get_session)]
DatasetDep = Annotated[Dataset, Depends(get_dataset)]
DatasetOptDep = Annotated[Dataset | None, Depends(get_dataset_opt)]
ImportDep = Annotated[ImportService, Depends(get_import_service)]
SyncDep = Annotated[SyncService, Depends(get_sync_service)]
RefDep = Annotated[ReferenceService, Depends(get_reference)]


def rsn_key(rsn: str) -> str:
    key = normalize_rsn(rsn)
    if not key:
        raise HTTPException(status_code=422, detail="Empty RSN")
    if not RSN_VALID.fullmatch(key):
        raise HTTPException(status_code=422, detail=RSN_RULE)
    return key


def valid_rsn(rsn: str) -> str:
    """Router-level dependency: validates the {rsn} path parameter first."""
    return rsn_key(rsn)


def touch_profile(s: Session, rsn: str) -> models.Profile:
    """get_or_create_profile that survives a concurrent create of the same key."""
    rsn_key(rsn)
    try:
        p = profiles.get_or_create_profile(s, rsn)
    except IntegrityError:
        s.rollback()
        p = profiles.get_or_create_profile(s, rsn)
    s.commit()
    return p


def existing_profile(s: Session, rsn: str) -> models.Profile:
    """Fetch the profile, creating it (without touching its display name) if new."""
    key = rsn_key(rsn)
    p = s.get(models.Profile, key)
    if p is None:
        p = touch_profile(s, rsn)
    return p
