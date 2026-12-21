import json
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from cla.api import deps
from cla.api.app import create_app
from cla.config import Settings
from cla.db import models, profiles
from cla.db.session import make_session_factory, run_migrations
from cla.engine.model import RateOverride
from cla.temple.service import SyncService

CSRF = {"X-Requested-With": "cla"}
FIX = Path(__file__).parent / "fixtures"
OK = json.loads((FIX / "temple_ok.json").read_text())
LONG = "Looting skeletons in the ancient cavern (my notes / ancient page)"
LONG_URL = "Looting%20skeletons%20in%20the%20ancient%20cavern%20(my%20notes%20%2F%20ancient%20page)"


def make_settings(tmp_path, xlsx) -> Settings:
    return Settings(
        database_path=str(tmp_path / "app.db"),
        sheet_xlsx_path=str(xlsx),
        static_dir=str(tmp_path / "nostatic"),
    )


def wait_active(c: TestClient, timeout=5.0) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        d = c.get("/api/dataset").json()
        if d["active"] or (d["last_attempt"] and d["last_attempt"]["ok"] is False):
            return d
        time.sleep(0.05)
    raise AssertionError("dataset did not load")


def make_sync(s, bucket) -> SyncService:
    sf = make_session_factory(s.database_path)
    bucket.append(sf)
    return SyncService(
        sf,
        s,
        client_factory=lambda: httpx.Client(
            transport=httpx.MockTransport(lambda req: httpx.Response(200, json=OK))
        ),
    )


@pytest.fixture
def sync_sfs():
    bucket: list = []
    yield bucket
    for sf in bucket:
        sf.kw["bind"].dispose()


@pytest.fixture
def client(tmp_path, sync_sfs):
    s = make_settings(tmp_path, FIX / "mini_sheet.xlsx")
    sync = make_sync(s, sync_sfs)
    app = create_app(s, start_scheduler=False, sync_service=sync)
    with TestClient(app, headers=CSRF) as c:
        d = wait_active(c)
        assert d["active"]
        yield c


def sf_of(client):
    return client.app.state.session_factory


def slot(client, rsn, item_id):
    rows = client.get(f"/api/rsn/{rsn}/slots").json()
    return next(r for r in rows if r["item_id"] == item_id)


def test_dataset_info(client):
    d = client.get("/api/dataset").json()
    assert d["active"] and d["version"] and d["fetched_at"]
    assert d["last_attempt"]["ok"] is True
    assert d["refreshing"] is False


def test_browse(client):
    rows = client.get("/api/activities").json()
    assert len(rows) == 7
    sire = next(r for r in rows if r["name"].startswith("Killing abyssal sire"))
    assert sire["time_next_sheet_hours"] == pytest.approx(1.970258, abs=1 / 3600)
    assert isinstance(sire["tags"], list)


def test_rsn_sync_and_slots(client):
    p = client.get("/api/rsn/Test%20Player").json()
    assert p["rsn_key"] == "test player"
    assert p["display_name"] == "Test Player"
    assert p["sync"]["syncing"] is True
    s = slot(client, "Test%20Player", 25624)
    assert s["completed"] and s["source"] == "temple"
    assert client.get("/api/rsn/test_player").json()["sync"]["state"] == "fresh"
    assert [r["rsn_key"] for r in client.get("/api/rsns").json()] == ["test player"]


def test_rsn_activities_stats_detail(client):
    client.get("/api/rsn/Test%20Player")
    rows = client.get("/api/rsn/Test%20Player/activities").json()
    assert len(rows) == 7
    stats = client.get("/api/rsn/Test%20Player/stats").json()
    assert stats["completed"] >= 1 and len(stats["by_difficulty"]) == 10
    name = rows[0]["name"]
    d = client.get("/api/rsn/Test%20Player/activities/" + name).json()
    assert d["result"]["name"] == name
    assert client.get("/api/rsn/Test%20Player/activities/nope").status_code == 404


def test_overrides(client):
    client.get("/api/rsn/Test%20Player")
    url = "/api/rsn/Test%20Player/overrides/13262"
    assert client.put(url).status_code == 204
    assert slot(client, "Test%20Player", 13262)["source"] == "override"
    assert client.put("/api/rsn/Test%20Player/overrides/999999").status_code == 404
    assert client.delete(url).status_code == 204
    assert slot(client, "Test%20Player", 13262)["completed"] is False
    assert client.delete(url).status_code == 204


def test_rate_with_special_characters(client):
    base = "/api/rsn/Test%20Player"
    r = client.put(f"{base}/rates/{LONG_URL}", json={"cph": 10})
    assert r.status_code == 200
    d = client.get(f"{base}/activities/{LONG_URL}")
    assert d.status_code == 200
    res = d.json()["result"]
    assert res["name"] == LONG
    assert res["cph"] == 10 and res["cph_is_custom"] is True
    assert client.put(f"{base}/rates/Nope", json={"cph": 10}).status_code == 404
    assert client.put(f"{base}/rates/{LONG_URL}", json={"cph": -1}).status_code == 422
    assert client.put(f"{base}/rates/{LONG_URL}", json={}).status_code == 200
    assert client.get(f"{base}/activities/{LONG_URL}").json()["result"]["cph_is_custom"] is False
    assert client.delete(f"{base}/rates/Nope").status_code == 404
    assert client.delete(f"{base}/rates/{LONG_URL}").status_code == 204


def test_orphans(client):
    client.get("/api/rsn/Test%20Player")
    with sf_of(client)() as s:
        profiles.set_rate_override(s, "test player", "Old activity", RateOverride(5, None))
        profiles.set_item_override(s, "test player", 777777, True)
        s.commit()
    o = client.get("/api/rsn/Test%20Player/orphans").json()
    assert o["rates"] == [{"activity_name": "Old activity", "cph": 5.0, "extra_hours": None}]
    assert o["items"] == [{"item_id": 777777}]
    assert client.delete("/api/rsn/Test%20Player/rates/Old%20activity").status_code == 204
    assert client.get("/api/rsn/Test%20Player/orphans").json()["rates"] == []


def test_settings_ironman(client):
    client.get("/api/rsn/Test%20Player")
    r = client.put("/api/rsn/Test%20Player/settings", json={"is_ironman": True})
    assert r.status_code == 200
    rows = client.get("/api/rsn/Test%20Player/activities").json()
    assert next(x for x in rows if x["name"].startswith("Killing abyssal sire"))["cph"] == 44
    assert client.get("/api/rsn/Test%20Player").json()["is_ironman"] is True


def test_sync_cooldown(client):
    client.get("/api/rsn/Test%20Player")  # page-open sync
    r = client.post("/api/rsn/Test%20Player/sync")
    assert r.status_code == 429
    assert r.json()["detail"] == "Sync cooling down"
    assert r.json()["sync"]["state"] == "fresh"


def test_sync_now_accepted(tmp_path, sync_sfs):
    s = make_settings(tmp_path, FIX / "mini_sheet.xlsx")
    sync = make_sync(s, sync_sfs)
    with TestClient(create_app(s, start_scheduler=False, sync_service=sync), headers=CSRF) as c:
        wait_active(c)
        r = c.post("/api/rsn/New%20Guy/sync")
        assert r.status_code == 202
        assert r.json()["sync"]["state"] in ("never", "fresh")
        assert c.get("/api/rsn/new_guy").json()["sync"]["state"] == "fresh"


def test_unknown_api_path_is_json_404(client):
    r = client.get("/api/nothing")
    assert r.status_code == 404 and r.json()["detail"] == "Not Found"


def test_empty_rsn_rejected(client):
    assert client.get("/api/rsn/%20_%20").status_code == 422


def test_no_dataset_503(tmp_path):
    s = make_settings(tmp_path, tmp_path / "missing.xlsx")
    with TestClient(create_app(s, start_scheduler=False), headers=CSRF) as c:
        d = wait_active(c)
        assert d["active"] is False
        urls = [
            "/api/activities",
            "/api/rsn/x/activities",
            "/api/rsn/x/activities/foo",
            "/api/rsn/x/slots",
            "/api/rsn/x/stats",
            "/api/rsn/x/orphans",
        ]
        for u in urls:
            r = c.get(u)
            assert r.status_code == 503, u
            body = r.json()
            assert body["detail"] == "No dataset loaded yet"
            assert body["last_attempt"]["ok"] is False
        assert c.put("/api/rsn/x/overrides/1").status_code == 503
        assert c.put("/api/rsn/x/rates/a", json={"cph": 1}).status_code == 503
        assert c.get("/api/dataset").json()["active"] is False


def test_static_spa_fallback(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>spa</html>")
    (static / "assets" / "a.js").write_text("js")
    s = make_settings(tmp_path, FIX / "mini_sheet.xlsx")
    s.static_dir = str(static)
    with TestClient(create_app(s, start_scheduler=False), headers=CSRF) as c:
        wait_active(c)
        assert c.get("/assets/a.js").text == "js"
        assert "spa" in c.get("/some/route").text
        assert "spa" in c.get("/").text
        (tmp_path / "secret.txt").write_text("TOPSECRET")
        assert "TOPSECRET" not in c.get("/..%2Fsecret.txt").text
        assert "TOPSECRET" not in c.get("/%2e%2e/secret.txt").text
        assert c.get("/api/nothing").status_code == 404
        assert c.get("/api/dataset").json()["active"] is True


def test_touch_profile_survives_concurrent_create(session_factory, monkeypatch):
    real = profiles.get_or_create_profile
    calls = {"n": 0}

    def racing(s, rsn):
        calls["n"] += 1
        if calls["n"] == 1:
            with session_factory() as other:
                other.add(models.Profile(rsn_key="racer", display_name="racer"))
                other.commit()
            s.add(models.Profile(rsn_key="racer", display_name="Racer"))
            s.flush()  # IntegrityError, as if our SELECT had missed the row
        return real(s, rsn)

    monkeypatch.setattr(profiles, "get_or_create_profile", racing)
    with session_factory() as s:
        p = deps.touch_profile(s, "Racer")
        assert p.rsn_key == "racer" and p.display_name == "Racer"
    assert calls["n"] == 2


def test_put_null_rate_deletes_orphan(client):
    client.get("/api/rsn/Test%20Player")
    with sf_of(client)() as s:
        profiles.set_rate_override(s, "test player", "Old activity", RateOverride(5, None))
        s.commit()
    r = client.put(
        "/api/rsn/Test%20Player/rates/Old%20activity", json={"cph": None, "extra_hours": None}
    )
    assert r.status_code == 200
    assert client.get("/api/rsn/Test%20Player/orphans").json()["rates"] == []
    r = client.put("/api/rsn/Test%20Player/rates/Ghost", json={})
    assert r.status_code == 404


def test_rate_rejects_non_finite(client):
    u = "/api/rsn/Test%20Player/rates/" + LONG_URL
    assert client.put(u, content='{"cph": 1e309}',
                      headers={"content-type": "application/json"}).status_code == 422


def test_404_leaves_no_profile(client):
    assert client.put("/api/rsn/Ghost%20Guy/overrides/999999").status_code == 404
    assert client.put("/api/rsn/Ghost%20Guy/rates/Nope", json={"cph": 1}).status_code == 404
    assert client.get("/api/rsns").json() == []


def test_failure_after_begin_releases_key(tmp_path, sync_sfs, monkeypatch):
    s = make_settings(tmp_path, FIX / "mini_sheet.xlsx")
    sync = make_sync(s, sync_sfs)
    boom = {"n": 0}
    real = sync.status

    def flaky(key):
        boom["n"] += 1
        if boom["n"] == 1:
            raise RuntimeError("boom")
        return real(key)

    monkeypatch.setattr(sync, "status", flaky)
    app = create_app(s, start_scheduler=False, sync_service=sync)
    with TestClient(app, raise_server_exceptions=False, headers=CSRF) as c:
        wait_active(c)
        assert c.get("/api/rsn/Test%20Player").status_code == 500
        assert "test player" not in sync._in_flight
        boom["n"] = 0
        assert c.post("/api/rsn/Test%20Player/sync").status_code == 500
        assert "test player" not in sync._in_flight


# ---- RSN validation (I3a) ----

RSN_ROUTES = [
    ("get", "/api/rsn/{}"),
    ("post", "/api/rsn/{}/sync"),
    ("get", "/api/rsn/{}/activities"),
    ("get", "/api/rsn/{}/activities/x"),
    ("get", "/api/rsn/{}/slots"),
    ("get", "/api/rsn/{}/stats"),
    ("get", "/api/rsn/{}/orphans"),
    ("put", "/api/rsn/{}/settings"),
    ("put", "/api/rsn/{}/overrides/25624"),
    ("delete", "/api/rsn/{}/overrides/25624"),
    ("put", "/api/rsn/{}/rates/x"),
    ("delete", "/api/rsn/{}/rates/x"),
]


@pytest.mark.parametrize("bad", ["a" * 13, "bad%24name", "caf%C3%A9", "a.b", "x%21"])
def test_invalid_rsn_is_422_on_every_route(client, bad):
    for method, tpl in RSN_ROUTES:
        r = client.request(method.upper(), tpl.format(bad), json={})
        assert r.status_code == 422, (method, tpl, r.text)
        assert "1-12" in r.json()["detail"]
    assert client.get("/api/rsns").json() == []  # no profile was created


def test_invalid_rsn_is_422_before_dataset_check(tmp_path):
    s = make_settings(tmp_path, tmp_path / "missing.xlsx")
    with TestClient(create_app(s, start_scheduler=False), headers=CSRF) as c:
        wait_active(c)
        assert c.get("/api/rsn/" + "a" * 13 + "/activities").status_code == 422
        assert c.get("/api/rsn/ok/activities").status_code == 503


def test_valid_rsn_edges(client):
    assert client.get("/api/rsn/Twelve%20Chars").status_code == 200  # 12 with a space
    assert client.get("/api/rsn/a_b-c").json()["rsn_key"] == "a b c"
    assert client.get("/api/rsn/" + "a" * 12).status_code == 200
    assert client.get("/api/rsn/ab%20%20%20cd").json()["rsn_key"] == "ab cd"


# ---- global Temple cap (I3b) ----


def test_global_cap_sync_busy_and_page_open(tmp_path, sync_sfs):
    s = make_settings(tmp_path, FIX / "mini_sheet.xlsx")
    s.max_concurrent_syncs = 1
    sync = make_sync(s, sync_sfs)
    with TestClient(create_app(s, start_scheduler=False, sync_service=sync), headers=CSRF) as c:
        wait_active(c)
        assert sync.begin("occupier")  # holds the only slot
        p = c.get("/api/rsn/Newcomer").json()
        assert p["sync"]["syncing"] is False and p["sync"]["state"] == "never"
        r = c.post("/api/rsn/Newcomer/sync")
        assert r.status_code == 429
        body = r.json()
        assert body["detail"] == "Sync busy, try again shortly"
        assert body["sync"]["state"] == "never"
        sync.release("occupier")
        assert c.post("/api/rsn/Newcomer/sync").status_code == 202


# ---- CSRF header, refresh cooldown (M2) ----


def test_state_changing_requests_need_header(client):
    client.get("/api/rsn/Test%20Player")
    bare = {"X-Requested-With": ""}
    for method, url in [
        ("post", "/api/dataset/refresh"),
        ("post", "/api/rsn/Test%20Player/sync"),
        ("put", "/api/rsn/Test%20Player/overrides/13262"),
        ("delete", "/api/rsn/Test%20Player/overrides/13262"),
        ("put", "/api/rsn/Test%20Player/settings"),
    ]:
        r = client.request(method.upper(), url, headers=bare)
        assert r.status_code == 403, url
    assert client.get("/api/dataset", headers=bare).status_code == 200


def test_refresh_cooldown_and_running(tmp_path):
    s = make_settings(tmp_path, FIX / "mini_sheet.xlsx")
    with TestClient(create_app(s, start_scheduler=False), headers=CSRF) as c:
        wait_active(c)
        last = c.get("/api/dataset").json()["last_attempt"]
        r = c.post("/api/dataset/refresh")
        assert r.status_code == 429
        assert r.json() == {"detail": "Refresh cooling down", "last_attempt": last}
        # a running import keeps its behaviour: the running attempt id comes back
        c.app.state.settings.refresh_min_interval_seconds = 0
        r = c.post("/api/dataset/refresh")
        assert r.status_code == 202 and "attempt_id" in r.json()
        end = time.time() + 5
        while c.get("/api/dataset").json()["refreshing"] and time.time() < end:
            time.sleep(0.02)  # let the import thread finish before the engine is disposed


def test_dataset_exposes_ids(client):
    d = client.get("/api/dataset").json()
    assert isinstance(d["dataset_id"], int)
    assert d["sheet_id"] == "1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE"


# ---- misc ----


def test_missing_asset_404_and_index_no_cache(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>spa</html>")
    (static / "assets" / "a.js").write_text("js")
    s = make_settings(tmp_path, FIX / "mini_sheet.xlsx")
    s.static_dir = str(static)
    with TestClient(create_app(s, start_scheduler=False), headers=CSRF) as c:
        wait_active(c)
        assert c.get("/assets/gone-abc123.js").status_code == 404
        assert c.get("/assets/nested/dir").status_code == 404
        assert c.get("/favicon.ico").status_code == 404
        assert c.get("/missing.css").status_code == 404
        assert c.get("/assets/a.js").status_code == 200
        for u in ("/", "/rsn/Some%20Name/slots", "/index.html"):
            r = c.get(u)
            assert r.status_code == 200 and "spa" in r.text
            assert r.headers["cache-control"] == "no-cache"


def test_database_parent_dir_is_created(tmp_path):
    s = make_settings(tmp_path, FIX / "mini_sheet.xlsx")
    s.database_path = str(tmp_path / "deep" / "er" / "app.db")
    with TestClient(create_app(s, start_scheduler=False), headers=CSRF) as c:
        assert wait_active(c)["active"]
    assert (tmp_path / "deep" / "er" / "app.db").exists()


def test_pct_complete_is_a_fraction(client):
    rows = client.get("/api/activities").json()
    assert all(0 <= r["pct_complete"] <= 1 for r in rows)
    assert any(0 < r["pct_complete"] < 1 or r["pct_complete"] == 0 for r in rows)
    client.get("/api/rsn/Test%20Player")  # page-open sync loads the Temple fixture
    rows = client.get("/api/rsn/Test%20Player/activities").json()
    partial = [r for r in rows if r["slots_left"] not in (0, r["slots_total"])]
    assert partial
    for r in partial:
        assert r["pct_complete"] == pytest.approx(1 - r["slots_left"] / r["slots_total"])
        assert 0 < r["pct_complete"] < 1


# ---- refresh interval depends on the last attempt's outcome ----


def _age_last_attempt(c, seconds, ok):
    from datetime import timedelta

    with sf_of(c)() as s:
        a = s.get(models.ImportAttempt,
                  s.query(models.ImportAttempt).order_by(models.ImportAttempt.id.desc()).first().id)
        a.started_at = models.utcnow() - timedelta(seconds=seconds)
        a.ok = ok
        s.commit()


def test_refresh_after_failed_attempt_uses_30s(client):
    _age_last_attempt(client, 31, False)
    assert client.post("/api/dataset/refresh").status_code == 202
    end = time.time() + 5
    while client.get("/api/dataset").json()["refreshing"] and time.time() < end:
        time.sleep(0.02)


def test_refresh_after_failed_attempt_10s_is_429(client):
    _age_last_attempt(client, 10, False)
    assert client.post("/api/dataset/refresh").status_code == 429


def test_refresh_after_success_60s_is_429(client):
    _age_last_attempt(client, 60, True)
    r = client.post("/api/dataset/refresh")
    assert r.status_code == 429 and r.json()["detail"] == "Refresh cooling down"
