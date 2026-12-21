"""Per-RSN sync of the TempleOSRS log with cache window, cooldown and fallback.

`begin(key)` requires nothing: it creates the profile (display name = key) if
missing, so the cooldown stamp always has a row to live on.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

import httpx

from cla.config import Settings
from cla.db import models, profiles
from cla.db.models import utcnow
from cla.temple.client import (
    TIMEOUT_SECONDS,
    TempleError,
    TempleLog,
    TempleStats,
    default_client,
    fetch_temple_log,
    fetch_temple_stats,
)

log_ = logging.getLogger(__name__)

# An in-flight mark whose run() never happened expires after twice the Temple timeout.
STALE_AFTER = timedelta(seconds=2 * TIMEOUT_SECONDS)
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
        self._in_flight: dict[str, datetime] = {}  # key -> when begin() marked it

    def needs_sync(self, key: str) -> bool:
        with self._sf() as s:
            log = profiles.get_log(s, key)
            if log is None:
                return True
            age = self._clock() - log.fetched_at
            return age > timedelta(minutes=self._settings.temple_cache_minutes)

    def _prune_stale(self, now: datetime) -> None:
        """Caller holds the lock."""
        for k, started in list(self._in_flight.items()):
            if now - started > STALE_AFTER:
                del self._in_flight[k]

    def begin(self, key: str) -> bool:
        return self.try_begin(key) == "started"

    def try_begin(self, key: str) -> Literal["started", "inflight", "cooldown", "busy"]:
        """Claim a sync for `key`. "busy" means the global concurrency cap is full."""
        with self._lock:
            now = self._clock()
            self._prune_stale(now)
            if key in self._in_flight:
                return "inflight"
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
                    return "cooldown"
                if len(self._in_flight) >= self._settings.max_concurrent_syncs:
                    s.commit()
                    return "busy"
                p.last_sync_attempt_at = now
                s.commit()
            self._in_flight[key] = now
            return "started"

    def release(self, key: str) -> None:
        """Drop the in-flight mark of a `begin` whose `run` will never happen."""
        with self._lock:
            self._in_flight.pop(key, None)

    def run(self, key: str) -> None:
        try:
            self._sync(key)
        finally:
            with self._lock:
                self._in_flight.pop(key, None)

    def _sync(self, key: str) -> None:
        with self._sf() as s:
            p = s.get(models.Profile, key)
            display = p.display_name if p is not None else key
        error: str | None = None
        log: TempleLog | None = None
        stats: TempleStats | None = None
        try:
            client = self._client_factory()
            try:
                log = fetch_temple_log(client, self._settings.temple_base_url, display)
                stats = self._fetch_stats(client, display)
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
            if stats is not None:
                profiles.upsert_stats(s, key, stats, self._clock())
            profiles.set_sync_error(s, key, error)
            s.commit()

    def _fetch_stats(self, client: httpx.Client, display: str) -> TempleStats | None:
        """Levels and kills are a bonus: losing them must never fail a log sync."""
        try:
            return fetch_temple_stats(client, self._settings.temple_base_url, display)
        except Exception:
            log_.warning("Temple stats fetch failed", exc_info=True)
            return None

    def status(self, key: str) -> SyncStatus:
        with self._lock:
            self._prune_stale(self._clock())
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
