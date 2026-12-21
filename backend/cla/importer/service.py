import threading
from collections.abc import Callable

import httpx
from sqlalchemy.orm import Session, sessionmaker

from cla.config import Settings
from cla.db import datasets as db
from cla.importer.parse import SheetFormatError, parse_workbook
from cla.importer.validate import content_hash, dataset_counts, validate_dataset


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

    def refresh(self) -> int:
        """Run an import, blocking. Returns the attempt id."""
        with self._lock:
            return self._run(None)

    def refresh_async(self) -> int:
        with self._guard:
            if not self._lock.acquire(blocking=False):
                assert self._current_attempt is not None
                return self._current_attempt
            try:
                with self._sf() as s:
                    attempt_id = db.start_attempt(s)
            except BaseException:
                self._lock.release()
                raise
            self._current_attempt = attempt_id

        def work() -> None:
            try:
                self._run(attempt_id)
            finally:
                self._lock.release()

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        return attempt_id

    def _run(self, attempt_id: int | None) -> int:
        with self._sf() as s:
            if attempt_id is None:
                attempt_id = db.start_attempt(s)
                self._current_attempt = attempt_id
            changed = False
            dataset_id: int | None = None
            error: str | None = None
            try:
                dataset_id, changed = self._import(s)
            except _Failure as e:
                s.rollback()
                error = str(e)
            except Exception as e:  # noqa: BLE001 - recorded as a failed attempt
                s.rollback()
                error = f"Import failed: {type(e).__name__}: {e}"
            db.finish_attempt(s, attempt_id, error is None, error, dataset_id)
        if changed:
            self._on_change()
        return attempt_id

    def _import(self, s: Session) -> tuple[int, bool]:
        try:
            data = self._fetch()
        except Exception as e:  # noqa: BLE001
            raise _Failure(f"Download failed: {e}") from e
        try:
            ds = parse_workbook(data)
        except SheetFormatError as e:
            raise _Failure("; ".join(e.reasons)) from e
        active = db.active_dataset(s)
        previous = None
        if active:
            previous = dataset_counts(db.load_dataset(s, active[0]))
        reasons = validate_dataset(ds, previous)
        if reasons:
            raise _Failure("; ".join(reasons))
        h = content_hash(ds)
        if active and active[1] == h:
            return active[0], False
        did = db.save_dataset(s, ds, h)
        db.activate(s, did)
        db.prune_datasets(s, self._settings.dataset_keep)
        s.commit()
        return did, True
