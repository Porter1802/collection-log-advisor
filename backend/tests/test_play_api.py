"""Reference data service, Temple stats, migration 0002 and the pick/goal/drop/compare endpoints."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from cla.api.app import create_app
from cla.config import Settings
from cla.db import profiles
from cla.db.session import make_session_factory, run_migrations
from cla.reference import PNG, ReferenceError_, ReferenceService, parse_prices, parse_wiki
from cla.temple.client import TempleLog, TempleStats, _unix, fetch_temple_stats
from test_api import CSRF, FIX, LONG, LONG_URL, make_settings, make_sync, slot, sync_sfs, wait_active  # noqa: F401

ME = "/api/rsn/Test%20Player"
FILLER = range(900_000, 901_200)
SIRE = "Killing abyssal sire (on task)"


def wiki_payload(comp=None, names=None, edited="2026-06-26T10:00:00Z"):
    comp = {**{str(i): 50.0 for i in FILLER}, **(comp or {})}
    items = [{"id": i, "name": f"x{i}", "tabs": ["Other"]} for i in FILLER]
    items += [{"id": i, "name": n, "tabs": ["Bosses"]} for i, n in (names or {}).items()]

    def page(title, content):
        rev = {"timestamp": edited, "slots": {"main": {"content": json.dumps(content)}}}
        return {"title": title, "revisions": [rev]}

    return {
        "query": {
            "pages": [
                page("Module:Collection log/completion.json", comp),
                page("Module:Collection log/data.json", items),
            ]
        }
    }


PRICES = {"data": {str(i): {"high": 110, "low": 90} for i in FILLER} | {"13262": {"high": None, "low": 7}}}


class Web:
    """Stub for the wiki, price and icon sites."""

    def __init__(self):
        self.wiki = wiki_payload({"13262": 1.5, "25624": 60.0}, {13262: "Orphan (wiki name)"})
        self.prices = PRICES
        self.status = 200
        self.icon_calls = 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if "icon" in req.url.path:
            self.icon_calls += 1
            return httpx.Response(200, content=PNG + b"x")
        body = self.wiki if "api.php" in req.url.path else self.prices
        return httpx.Response(self.status, json=body)


def make_ref(sf, settings, web):
    return ReferenceService(
        sf,
        settings,
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(web)),
        sleep=lambda _: None,
    )


@pytest.fixture
def web():
    return Web()


@pytest.fixture
def client(tmp_path, sync_sfs, web):  # noqa: F811
    s = make_settings(tmp_path, FIX / "mini_sheet.xlsx")
    sync = make_sync(s, sync_sfs)
    run_migrations(s.database_path)
    ref = make_ref(sync_sfs[0], s, web)
    ref.refresh(icons=False)
    app = create_app(s, start_scheduler=False, sync_service=sync, reference_service=ref)
    with TestClient(app, headers=CSRF) as c:
        assert wait_active(c)["active"]
        c.get(ME)
        yield c


def activity(client, name):
    return next(a for a in client.get(f"{ME}/activities").json() if a["name"] == name)


# ---- reference data ----


def test_parse_wiki_rejects_bad_data():
    blob, edited = parse_wiki(wiki_payload())
    assert len(blob["completion"]) == 1200 and edited.year == 2026
    for bad in ({}, {"query": {"pages": []}}, None, wiki_payload({"1": 101}), wiki_payload({"x": 1})):
        with pytest.raises(ReferenceError_):
            parse_wiki(bad)
    with pytest.raises(ReferenceError_, match="cut short"):
        parse_wiki(wiki_payload(), previous_count=2000)


def test_parse_prices():
    p = parse_prices(PRICES)
    assert p["900000"] == 100 and p["13262"] == 7
    for bad in ({}, {"data": {}}, {"data": []}, None):
        with pytest.raises(ReferenceError_):
            parse_prices(bad)


def test_bad_refresh_keeps_last_good(session_factory, tmp_path, web):
    ref = make_ref(session_factory, Settings(database_path=str(tmp_path / "x.db")), web)
    ref.refresh(icons=False)
    assert ref.data.completion[13262] == 1.5 and ref.errors == {}
    web.status = 500
    ref.refresh(icons=False)
    assert ref.data.completion[13262] == 1.5 and set(ref.errors) == {"wiki", "prices"}
    # and the copy survives a restart
    again = make_ref(session_factory, Settings(database_path=str(tmp_path / "x.db")), web)
    assert again.data.prices[13262] == 7


def test_icons_saved_once(session_factory, tmp_path, web):
    ref = make_ref(session_factory, Settings(database_path=str(tmp_path / "x.db")), web)
    ref.refresh()
    n = web.icon_calls
    assert n == len(ref.data.names) and ref.icon_path(13262).read_bytes().startswith(PNG)
    ref.refresh()
    assert web.icon_calls == n


def test_disabled_makes_no_requests(session_factory, tmp_path, web):
    s = Settings(database_path=str(tmp_path / "x.db"), reference_enabled=False)
    web.status = 500
    ref = make_ref(session_factory, s, web)
    ref.refresh()
    assert ref.errors == {} and web.icon_calls == 0


def test_icon_endpoint(client):
    ref = client.app.state.reference
    r = client.get("/api/icon/13262", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].endswith("/13262.png")
    ref.icon_dir.mkdir(exist_ok=True)
    ref.icon_path(13262).write_bytes(PNG)
    assert client.get("/api/icon/13262").headers["content-type"] == "image/png"
    assert client.get("/api/icon/999999").status_code == 404


def test_reference_status(client):
    d = client.get("/api/reference").json()
    assert d["completion_count"] == 1202 and d["completion_updated_at"].startswith("2026-06-26")


# ---- Temple ----


def test_dates_both_forms():
    assert _unix(1700000000) == _unix("1700000000") == 1700000000
    assert _unix("2024-12-31 00:00:00") == 1735603200
    assert _unix(None) is None and _unix("soon") is None and _unix(True) is None


def stats_of(payload, status=200):
    t = httpx.MockTransport(lambda r: httpx.Response(status, json=payload))
    with httpx.Client(transport=t) as c:
        return fetch_temple_stats(c, "https://t", "A B")


def test_stats_parse():
    got = stats_of(
        {
            "data": {
                "info": {}, "date": "2026-01-01", "Overall": 5, "Overall_level": 1500, "Slayer": 99999,
                "Slayer_level": 85, "Slayer_rank": 3, "Zulrah": 50, "Zulrah_ehb": 2, "Clue_easy": 7,
            }
        }
    )
    assert got == TempleStats({"Slayer": 85}, {"Zulrah": 50, "Clue_easy": 7})
    assert stats_of({"error": "x"}) is None and stats_of([], 500) is None and stats_of({"data": []}) is None


# ---- migration ----


def test_migration_keeps_existing_rows(tmp_path):
    from alembic import command
    from alembic.config import Config

    from cla.db.session import BACKEND_DIR

    path = str(tmp_path / "old.db")
    run_migrations(path)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_path"] = path
    command.downgrade(cfg, "0001")
    db = sqlite3.connect(path)
    db.execute("insert into profile (rsn_key, display_name, is_ironman, created_at)"
        " values ('a','A',1,'2026-01-01 00:00:00')")
    db.execute(
        "insert into player_log (rsn_key, fetched_at, total_finished, items)"
        " values ('a','2026-01-01 00:00:00',1,'{\"5\": 1}')"
    )
    db.commit()
    db.close()
    run_migrations(path)
    sf = make_session_factory(path)
    with sf() as s:
        log = profiles.get_log(s, "a")
        assert profiles.completed_ids(log) == {5} and profiles.log_dates(log) == {}
    sf.kw["bind"].dispose()


# ---- endpoints ----


def test_slots_enriched(client):
    r = slot(client, "Test%20Player", 13262)
    assert r["name"] == "Orphan (wiki name)"
    assert (r["completion_pct"], r["price"], r["tabs"]) == (1.5, 7, ["Bosses"])
    assert r["activities"][0] == SIRE and r["hours"] > 0
    done = slot(client, "Test%20Player", 25624)
    assert done["activities"] == [] and done["hours"] is None


def test_picks_endpoint(client):
    d = client.get(f"{ME}/picks?hours=1").json()
    assert d["has_completion"] and d["quick"]
    assert all(0 <= p["chance"] <= 1 for k in ("quick", "catchup", "rare") for p in d[k])
    assert client.get(f"{ME}/picks?hours=0").status_code == 422


def test_hide_and_restore(client):
    first = client.get(f"{ME}/picks").json()["quick"][0]["activity"]
    url = f"{ME}/hidden/" + first.replace("/", "%2F")
    assert client.put(url).status_code == 204
    assert client.put(url).status_code == 204
    assert first not in [p["activity"] for p in client.get(f"{ME}/picks").json()["quick"]]
    assert activity(client, first)["hidden"]
    assert client.get(f"{ME}/hidden").json()["hidden"] == [first]
    assert client.delete(url).status_code == 204
    assert not activity(client, first)["hidden"]
    assert client.put(f"{ME}/hidden/nope").status_code == 404


def test_goals(client):
    assert client.put(f"{ME}/goals/slot/13262").status_code == 204
    assert client.put(f"{ME}/goals/activity/{LONG_URL}").status_code == 204
    assert slot(client, "Test%20Player", 13262)["goal"] and activity(client, LONG)["goal"]
    goals = client.get(f"{ME}/picks").json()["goals"]
    assert {(g["item_id"] if not g["any_slot"] else g["activity"]) for g in goals} == {13262, LONG}
    assert client.delete(f"{ME}/goals/slot/13262").status_code == 204
    assert not slot(client, "Test%20Player", 13262)["goal"]
    for bad in ("slot/999999", "slot/abc", "activity/nope"):
        assert client.put(f"{ME}/goals/{bad}").status_code == 404
    assert client.put(f"{ME}/goals/other/1").status_code == 422


def test_levels_block_and_quests(client):
    with client.app.state.session_factory() as s:
        profiles.upsert_stats(s, "test player", TempleStats({"Slayer": 71}, {}), datetime.now(timezone.utc))
        s.commit()
    assert activity(client, SIRE)["blocked"] == ["Slayer 85 (you have 71)"]
    assert SIRE not in [p["activity"] for p in client.get(f"{ME}/picks").json()["quick"]]
    assert client.get(f"{ME}/hidden").json()["blocked"][SIRE]

    q = client.get(f"{ME}/quests").json()
    assert "Dragon Slayer II" in q["quests"] and q["missing"] == []
    assert client.put(f"{ME}/quests", json={"missing": ["Dragon Slayer II"]}).status_code == 204
    assert client.get(f"{ME}/quests").json()["missing"] == ["Dragon Slayer II"]
    assert client.put(f"{ME}/quests", json={"missing": ["Fake Quest"]}).status_code == 422


def test_progress(client):
    acts = client.get(f"{ME}/activities").json()
    found = None
    for a in acts:
        d = client.get(f"{ME}/activities/" + a["name"].replace("/", "%2F")).json()
        for it in d["items"]:
            if it["category"].startswith("exact") and it["k"] > 2 and it["state"] == "active":
                found = (a["name"], it)
    assert found, "mini sheet should have a fixed-count slot"
    name, it = found
    body = {"activity": name, "item_id": it["item_id"], "done": it["k"] - 1}
    assert client.put(f"{ME}/progress", json=body).status_code == 204

    def now():
        d = client.get(f"{ME}/activities/" + name.replace("/", "%2F")).json()
        return next(
            i for i in d["items"] if (i["item_id"], i["category"]) == (it["item_id"], it["category"])
        )

    assert now()["done_is_manual"] and now()["done_towards"] == it["k"] - 1
    assert client.put(f"{ME}/progress", json={**body, "done": None}).status_code == 204
    assert not now()["done_is_manual"]
    assert client.put(f"{ME}/progress", json={**body, "done": -1}).status_code == 422
    assert client.put(f"{ME}/progress", json={**body, "item_id": 1}).status_code == 404


def test_drops_leave_out_first_sync(client):
    now = datetime.now(timezone.utc)
    ts = lambda days: int((now - timedelta(days=days)).timestamp())  # noqa: E731
    log = TempleLog(3, {25624: 1, 13262: 1, 29895: 1}, {25624: ts(400), 13262: ts(3), 29895: ts(400)})
    with client.app.state.session_factory() as s:
        profiles.upsert_log(s, "test player", log, now)
        s.commit()
    d = client.get(f"{ME}/drops").json()
    assert [r["item_id"] for r in d["recent"]] == [13262]
    assert (d["week"], d["month"], d["year"]) == (1, 1, 1)
    assert len(d["months"]) == 12 and sum(m["count"] for m in d["months"]) == 1
    assert slot(client, "Test%20Player", 13262)["obtained_at"]


def test_drops_without_dates(client):
    with client.app.state.session_factory() as s:
        profiles.upsert_log(s, "test player", TempleLog(1, {25624: 1}), datetime.now(timezone.utc))
        s.commit()
    d = client.get(f"{ME}/drops").json()
    assert d["tracked_since"] is None and d["recent"] == []


def test_compare(client):
    assert client.get(f"{ME}/compare/Nobody").status_code == 404
    now = datetime.now(timezone.utc)
    with client.app.state.session_factory() as s:
        profiles.upsert_log(s, "test player", TempleLog(1, {25624: 1}), now)
        s.commit()
    client.get("/api/rsn/Friend")
    with client.app.state.session_factory() as s:
        profiles.upsert_log(s, "friend", TempleLog(1, {13262: 1}), now)
        s.commit()
    d = client.get(f"{ME}/compare/Friend").json()
    assert [x["item_id"] for x in d["only_them"]] == [13262]
    assert [x["item_id"] for x in d["only_me"]] == [25624]
    assert (d["my_total"], d["their_total"], d["both"]) == (1, 1, 0)
