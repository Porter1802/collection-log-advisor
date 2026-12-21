import threading

import httpx
from sqlalchemy import func, select

from cla.config import Settings
from cla.db import models
from cla.db.datasets import active_dataset, latest_attempt
from cla.importer.service import ImportService
from conftest import rename_header


def make(session_factory, fetch, on_change=lambda: None):
    return ImportService(session_factory, Settings(database_path="x"), fetch, on_change)


def attempt(session_factory, aid):
    with session_factory() as s:
        return s.get(models.ImportAttempt, aid)


def count(session_factory):
    with session_factory() as s:
        return s.scalar(select(func.count()).select_from(models.Dataset))


def test_first_refresh_activates(session_factory, mini_bytes):
    svc = make(session_factory, lambda: mini_bytes)
    a = attempt(session_factory, svc.refresh())
    assert a.ok is True and a.dataset_id is not None
    with session_factory() as s:
        assert active_dataset(s)[0] == a.dataset_id


def test_same_bytes_no_new_dataset(session_factory, mini_bytes):
    calls = []
    svc = make(session_factory, lambda: mini_bytes, lambda: calls.append(1))
    first = attempt(session_factory, svc.refresh())
    second = attempt(session_factory, svc.refresh())
    assert second.ok and second.dataset_id == first.dataset_id
    assert count(session_factory) == 1
    assert len(calls) == 1


def test_format_error_keeps_active(session_factory, mini_bytes):
    svc = make(session_factory, lambda: mini_bytes)
    first = attempt(session_factory, svc.refresh())
    bad = rename_header("Activity details", "Completions/hr (main)", "Zzz")(mini_bytes)
    svc2 = make(session_factory, lambda: bad)
    a = attempt(session_factory, svc2.refresh())
    assert a.ok is False and "Completions/hr (main)" in a.error
    with session_factory() as s:
        assert active_dataset(s)[0] == first.dataset_id
        assert latest_attempt(s).id == a.id


def test_download_failure(session_factory):
    def boom():
        raise httpx.ConnectError("no route")

    a = attempt(session_factory, make(session_factory, boom).refresh())
    assert a.ok is False and a.error.startswith("Download failed:")
    assert "no route" in a.error


def test_unreadable_workbook(session_factory):
    def boom():
        return b"not a zip"

    a = attempt(session_factory, make(session_factory, boom).refresh())
    assert a.ok is False
    assert a.error == "file is not a readable xlsx workbook: File is not a zip file"


def test_unexpected_exception_text(session_factory, mini_bytes, monkeypatch):
    import cla.importer.service as svc_mod

    def boom(*a, **k):
        raise RuntimeError("kaput")

    monkeypatch.setattr(svc_mod, "parse_workbook", boom)
    a = attempt(session_factory, make(session_factory, lambda: mini_bytes).refresh())
    assert a.error == "Import failed: RuntimeError: kaput"


def test_validation_failure(session_factory, mini_bytes, monkeypatch):
    import cla.importer.service as svc_mod

    monkeypatch.setattr(svc_mod, "validate_dataset", lambda ds, prev: ["a bad", "b bad"])
    a = attempt(session_factory, make(session_factory, lambda: mini_bytes).refresh())
    assert a.ok is False and a.error == "a bad; b bad"


def test_refresh_async_returns_running_attempt(session_factory, mini_bytes):
    gate = threading.Event()
    started = threading.Event()

    def slow():
        started.set()
        gate.wait(5)
        return mini_bytes

    svc = make(session_factory, slow)
    first = svc.refresh_async()
    assert started.wait(5)
    assert svc.running
    assert svc.refresh_async() == first
    gate.set()
    svc._thread.join(5)
    assert not svc.running
    assert attempt(session_factory, first).ok is True


def test_refresh_async_during_blocking_refresh(session_factory, mini_bytes):
    gate = threading.Event()
    started = threading.Event()

    def slow():
        started.set()
        gate.wait(5)
        return mini_bytes

    svc = make(session_factory, slow)
    result = []
    t = threading.Thread(target=lambda: result.append(svc.refresh()))
    t.start()
    assert started.wait(5)
    aid = svc.refresh_async()
    gate.set()
    t.join(5)
    assert aid == result[0]
    assert attempt(session_factory, aid).ok is True


def test_finish_failure_still_finishes_attempt(session_factory, mini_bytes, monkeypatch):
    import cla.importer.service as svc_mod

    real = svc_mod.db.finish_attempt
    calls = []

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("db hiccup")
        return real(*a, **k)

    monkeypatch.setattr(svc_mod.db, "finish_attempt", flaky)
    a = attempt(session_factory, make(session_factory, lambda: mini_bytes).refresh())
    assert a.finished_at is not None and a.ok is True


def test_on_change_failure_leaves_finished_attempt(session_factory, mini_bytes):
    def bad():
        raise RuntimeError("cache reload failed")

    svc = make(session_factory, lambda: mini_bytes, bad)
    a = attempt(session_factory, svc.refresh())
    assert a.finished_at is not None and a.ok is True


def test_recover_stale_attempts(session_factory):
    from cla.db.datasets import start_attempt

    with session_factory() as s:
        orphan = start_attempt(s)
    make(session_factory, lambda: b"").recover_stale_attempts()
    a = attempt(session_factory, orphan)
    assert a.ok is False and a.error == "Interrupted (app restarted)"
    assert a.finished_at is not None


def test_unchanged_refresh_bumps_fetched_at(session_factory, mini_bytes):
    from datetime import timedelta

    svc = make(session_factory, lambda: mini_bytes)
    first = attempt(session_factory, svc.refresh())
    old = models.utcnow() - timedelta(days=10)
    with session_factory() as s:
        s.get(models.Dataset, first.dataset_id).fetched_at = old
        s.commit()
    second = attempt(session_factory, svc.refresh())
    assert second.ok and second.dataset_id == first.dataset_id
    with session_factory() as s:
        fetched = s.get(models.Dataset, first.dataset_id).fetched_at
    assert fetched > old + timedelta(days=9)


def test_rejection_text_is_capped(session_factory, mini_bytes, monkeypatch, caplog):
    import cla.importer.service as svc_mod

    reasons = [f"bad {i}" for i in range(25)]
    monkeypatch.setattr(svc_mod, "validate_dataset", lambda ds, prev: reasons)
    with caplog.at_level("WARNING"):
        a = attempt(session_factory, make(session_factory, lambda: mini_bytes).refresh())
    assert a.error == "; ".join(reasons[:10]) + "; …and 15 more"
    assert "bad 24" not in a.error and "bad 24" in caplog.text
