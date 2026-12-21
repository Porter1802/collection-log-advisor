import logging
import threading
from collections.abc import Callable

import httpx
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from cla.config import Settings
from cla.db import datasets as db
from cla.db.models import Dataset, ImportAttempt, utcnow
from cla.importer.parse import SheetFormatError, parse_workbook
from cla.importer.validate import content_hash, dataset_counts, validate_dataset

log = logging.getLogger(__name__)

MAX_REASONS = 10


def summarize_reasons(reasons: list[str]) -> str:
    """Banner text: the first MAX_REASONS reasons, then "...and N more". Full list goes to the log."""
    if len(reasons) > MAX_REASONS:
        log.warning("Import rejected, %d reasons: %s", len(reasons), "; ".join(reasons))
    else:
        log.warning("Import rejected: %s", "; ".join(reasons))
    shown = "; ".join(reasons[:MAX_REASONS])
    extra = len(reasons) - MAX_REASONS
    return f"{shown}; …and {extra} more" if extra > 0 else shown


class _Failure(Exception):
    pass


class ImportService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
        fetch: Callable[[], bytes] | None = None,
        on_change: Callable[[], None] = lambda: None,
    ) -> None:
        self._sf = session_factory
        self._settings = settings
        self._fetch = fetch or self._default_fetch
        self._on_change = on_change
        self._lock = threading.Lock()
        self._guard = threading.Lock()
        self._current_attempt: int | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._lock.locked()

    def _default_fetch(self) -> bytes:
        path = self._settings.sheet_xlsx_path
        if path:
            with open(path, "rb") as f:
                return f.read()
        url = f"https://docs.google.com/spreadsheets/d/{self._settings.sheet_id}/export?format=xlsx"
        resp = httpx.get(url, timeout=60, follow_redirects=True)
        resp.raise_for_status()
        return resp.content

    def _begin(self) -> int | None:
        """Take the lock and create the attempt row atomically; None if busy."""
        with self._guard:
            if not self._lock.acquire(blocking=False):
                return None
            try:
                with self._sf() as s:
                    attempt_id = db.start_attempt(s)
            except BaseException:
                self._lock.release()
                raise
            self._current_attempt = attempt_id
            return attempt_id

    def _end(self) -> None:
        with self._guard:
            self._current_attempt = None
            self._lock.release()

    def refresh(self) -> int:
        """Run an import, blocking. Returns the attempt id."""
        while True:
            attempt_id = self._begin()
            if attempt_id is not None:
                break
            with self._lock:  # wait for the running import, then retry
                pass
        try:
            return self._run(attempt_id)
        finally:
            self._end()

    def refresh_async(self) -> int:
        while True:
            attempt_id = self._begin()
            if attempt_id is not None:
                break
            with self._guard:
                if self._current_attempt is not None:
                    return self._current_attempt
            # the run ended between the two steps; try again

        def work() -> None:
            try:
                self._run(attempt_id)
            except Exception:
                log.exception("Import thread failed")
            finally:
                self._end()

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        return attempt_id

    def recover_stale_attempts(self) -> None:
        """Mark attempts left unfinished by a crash or restart as failed."""
        with self._sf() as s:
            s.execute(
                update(ImportAttempt)
                .where(ImportAttempt.finished_at.is_(None))
                .values(finished_at=utcnow(), ok=False, error="Interrupted (app restarted)")
            )
            s.commit()

    def _run(self, attempt_id: int) -> int:
        changed = False
        dataset_id: int | None = None
        error: str | None = None
        s = self._sf()
        try:
            try:
                dataset_id, changed = self._import(s)
            except _Failure as e:
                s.rollback()
                error = str(e)
            except Exception as e:  # noqa: BLE001 - recorded as a failed attempt
                s.rollback()
                error = f"Import failed: {type(e).__name__}: {e}"
            try:
                db.finish_attempt(s, attempt_id, error is None, error, dataset_id)
            except Exception:
                log.exception("finish_attempt failed; retrying with a fresh session")
                try:
                    with self._sf() as s2:
                        db.finish_attempt(s2, attempt_id, error is None, error, dataset_id)
                except Exception:
                    log.exception("finish_attempt failed for attempt %s", attempt_id)
        finally:
            s.close()
        if changed:
            try:
                self._on_change()
            except Exception:
                log.exception("on_change callback failed")
        return attempt_id

    def _import(self, s: Session) -> tuple[int, bool]:
        try:
            data = self._fetch()
        except Exception as e:  # noqa: BLE001
            raise _Failure(f"Download failed: {e}") from e
        try:
            ds = parse_workbook(data)
        except SheetFormatError as e:
            raise _Failure(summarize_reasons(list(e.reasons))) from e
        active = db.active_dataset(s)
        previous = None
        if active:
            previous = dataset_counts(db.load_dataset(s, active[0]))
        reasons = validate_dataset(ds, previous)
        if reasons:
            raise _Failure(summarize_reasons(reasons))
        h = content_hash(ds)
        if active and active[1] == h:
            # unchanged sheet: still record that we checked, so the stale banner means stale
            s.execute(
                update(Dataset).where(Dataset.id == active[0]).values(fetched_at=utcnow())
            )
            s.commit()
            return active[0], False
        did = db.save_dataset(s, ds, h)
        db.activate(s, did)
        db.prune_datasets(s, self._settings.dataset_keep)
        s.commit()
        return did, True
