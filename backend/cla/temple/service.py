"""Per-RSN sync of the TempleOSRS log with cache window, cooldown and fallback.

`begin(key)` requires nothing: it creates the profile (display name = key) if
missing, so the cooldown stamp always has a row to live on.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

import httpx

from cla.config import Settings
from cla.db import models, profiles
from cla.db.models import utcnow
from cla.temple.client import TempleError, TempleLog, default_client, fetch_temple_log

EMPTY_LOG_ERROR = "Temple returned an empty log; keeping the cached one"


@dataclass(frozen=True, slots=True)
class SyncStatus:
    state: Literal["fresh", "fallback", "never"]
    synced_at: datetime | None
    error: str | None
    syncing: bool


class SyncService:
    def __init__(
        self,
        session_factory,
        settings: Settings,
        client_factory: Callable[[], httpx.Client] = default_client,
        clock: Callable[[], datetime] = utcnow,
    ):
        self._sf = session_factory
        self._settings = settings
        self._client_factory = client_factory
        self._clock = clock
        self._lock = threading.Lock()
        self._in_flight: set[str] = set()

    def needs_sync(self, key: str) -> bool:
        with self._sf() as s:
            log = profiles.get_log(s, key)
            if log is None:
                return True
            age = self._clock() - log.fetched_at
            return age > timedelta(minutes=self._settings.temple_cache_minutes)

    def begin(self, key: str) -> bool:
        with self._lock:
            if key in self._in_flight:
                return False
            now = self._clock()
            with self._sf() as s:
                p = s.get(models.Profile, key)
                if p is None:
                    p = models.Profile(rsn_key=key, display_name=key)
                    s.add(p)
                last = p.last_sync_attempt_at
                if last is not None and now - last <= timedelta(
                    seconds=self._settings.temple_cooldown_seconds
                ):
                    s.commit()
                    return False
                p.last_sync_attempt_at = now
                s.commit()
            self._in_flight.add(key)
            return True

    def release(self, key: str) -> None:
        """Drop the in-flight mark of a `begin` whose `run` will never happen."""
        with self._lock:
            self._in_flight.discard(key)

    def run(self, key: str) -> None:
        try:
            self._sync(key)
        finally:
            with self._lock:
                self._in_flight.discard(key)

    def _sync(self, key: str) -> None:
        with self._sf() as s:
            p = s.get(models.Profile, key)
            display = p.display_name if p is not None else key
        error: str | None = None
        log: TempleLog | None = None
        try:
            client = self._client_factory()
            try:
                log = fetch_temple_log(client, self._settings.temple_base_url, display)
            finally:
                client.close()
        except TempleError as exc:
            error = str(exc)
        except Exception as exc:  # never let a sync crash the worker thread
            error = f"Temple request failed: {str(exc) or type(exc).__name__}"
        with self._sf() as s:
            if log is not None:
                cached = profiles.get_log(s, key)
                if not log.items and cached is not None and cached.items:
                    error = EMPTY_LOG_ERROR
                else:
                    profiles.upsert_log(s, key, log, self._clock())
            profiles.set_sync_error(s, key, error)
            s.commit()

    def status(self, key: str) -> SyncStatus:
        with self._lock:
            syncing = key in self._in_flight
        with self._sf() as s:
            log = profiles.get_log(s, key)
            p = s.get(models.Profile, key)
            error = p.last_sync_error if p is not None else None
            synced_at = log.fetched_at if log is not None else None
        if log is None:
            state = "never"
        elif error:
            state = "fallback"
        else:
            state = "fresh"
        return SyncStatus(state, synced_at, error, syncing)
