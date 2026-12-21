import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
import respx

from cla.config import Settings
from cla.db import models, profiles
from cla.engine.model import RateOverride
from cla.temple.client import TempleError, TempleLog, fetch_temple_log, temple_url
from cla.temple.service import EMPTY_LOG_ERROR, SyncService

FIX = Path(__file__).parent / "fixtures"
BASE = "https://templeosrs.com"
API = f"{BASE}/api/collection-log/player_collection_log.php"
OK = json.loads((FIX / "temple_ok.json").read_text())
NOT_FOUND = json.loads((FIX / "temple_not_found.json").read_text())


class Clock:
    def __init__(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, **kw):
        self.now += timedelta(**kw)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def svc(session_factory, clock):
    return SyncService(session_factory, Settings(database_path="x"), clock=clock)


def fetch(payload=None, status=200, **kw):
    with respx.mock:
        respx.get(API).mock(return_value=httpx.Response(status, json=payload, **kw))
        with httpx.Client() as c:
            return fetch_temple_log(c, BASE, "Iron Man")


def test_url_plus_for_spaces():
    assert temple_url(BASE, "Iron Man").endswith(
        "player=Iron+Man&categories=all&onlyitems=1&dateformat=unix"
    )
    assert "player=a%26b" in temple_url(BASE, "a&b")


@respx.mock
def test_user_agent_sent(svc, session_factory):
    route = respx.get(API).mock(return_value=httpx.Response(200, json=OK))
    with session_factory() as s:
        profiles.get_or_create_profile(s, "Iron Man")
        s.commit()
    assert svc.begin("iron man")
    svc.run("iron man")
    req = route.calls.last.request
    assert req.headers["user-agent"] == "collection-log-advisor (self-hosted)"
    assert "player=Iron+Man" in str(req.url)


def test_parse_ok():
    assert fetch(OK) == TempleLog(total=2, items={25624: 1, 29895: 3})


def test_not_found_message():
    with pytest.raises(TempleError, match="Player not found"):
        fetch(NOT_FOUND)


def test_nested_data_error():
    with pytest.raises(TempleError, match="boom"):
        fetch({"data": {"error": "boom"}})


@pytest.mark.parametrize("payload", [[], {"data": []}, {"data": {"items": "x"}},
                                     {"data": {"items": [{"nope": 1}]}}])
def test_unexpected_shape(payload):
    with pytest.raises(TempleError, match="Unexpected Temple response"):
        fetch(payload)


def test_http_500():
    with pytest.raises(TempleError, match="Temple request failed"):
        fetch(None, 500)


def test_invalid_json():
    with respx.mock:
        respx.get(API).mock(return_value=httpx.Response(200, content=b"<html>"))
        with httpx.Client() as c, pytest.raises(TempleError, match="Unexpected Temple response"):
            fetch_temple_log(c, BASE, "x")


def test_empty_message_timeout():
    with respx.mock:
        respx.get(API).mock(side_effect=httpx.ReadTimeout(""))
        with httpx.Client() as c, pytest.raises(TempleError) as ei:
            fetch_temple_log(c, BASE, "x")
    assert str(ei.value) == "Temple request failed: ReadTimeout"


def test_timeout():
    with respx.mock:
        respx.get(API).mock(side_effect=httpx.ConnectTimeout("slow"))
        with httpx.Client() as c, pytest.raises(TempleError, match="Temple request failed"):
            fetch_temple_log(c, BASE, "x")


def go(svc, key="iron man"):
    assert svc.begin(key)
    svc.run(key)


@respx.mock
def test_success_then_failure_falls_back(svc, clock):
    route = respx.get(API)
    route.mock(return_value=httpx.Response(200, json=OK))
    go(svc)
    st = svc.status("iron man")
    assert st.state == "fresh" and st.error is None and st.synced_at == clock.now
    clock.advance(seconds=61)
    route.mock(return_value=httpx.Response(500))
    go(svc)
    st = svc.status("iron man")
    assert st.state == "fallback" and "Temple request failed" in st.error
    assert st.synced_at is not None and not st.syncing


@respx.mock
def test_never(svc):
    assert svc.status("nobody").state == "never"


@respx.mock
def test_empty_log_keeps_cache(svc, clock, session_factory):
    route = respx.get(API)
    route.mock(return_value=httpx.Response(200, json=OK))
    go(svc)
    clock.advance(seconds=61)
    route.mock(return_value=httpx.Response(200, json={"data": {"items": []}}))
    go(svc)
    st = svc.status("iron man")
    assert st.state == "fallback" and st.error == EMPTY_LOG_ERROR
    with session_factory() as s:
        log = profiles.get_log(s, "iron man")
        assert profiles.log_items(log) == {25624: 1, 29895: 3} and log.total_finished == 2
        assert profiles.completed_ids(log) == frozenset({25624, 29895})
        assert profiles.completed_ids(None) == frozenset()


@respx.mock
def test_empty_log_without_cache_is_stored(svc):
    respx.get(API).mock(return_value=httpx.Response(200, json={"data": {"items": []}}))
    go(svc)
    assert svc.status("iron man").state == "fresh"


@respx.mock
def test_double_begin_single_request_and_cooldown(svc, clock):
    route = respx.get(API).mock(return_value=httpx.Response(200, json=OK))
    assert svc.begin("iron man") is True
    assert svc.status("iron man").syncing is True
    assert svc.begin("iron man") is False
    svc.run("iron man")
    assert svc.begin("iron man") is False  # cooldown
    clock.advance(seconds=60)
    assert svc.begin("iron man") is False  # not yet past cooldown
    clock.advance(seconds=1)
    assert svc.begin("iron man") is True
    assert route.call_count == 1


@respx.mock
def test_needs_sync(svc, clock):
    respx.get(API).mock(return_value=httpx.Response(200, json=OK))
    assert svc.needs_sync("iron man")
    go(svc)
    clock.advance(minutes=14)
    assert not svc.needs_sync("iron man")
    clock.advance(minutes=2)
    assert svc.needs_sync("iron man")


def test_profile_normalisation(session_factory):
    with session_factory() as s:
        a = profiles.get_or_create_profile(s, "Iron_Man")
        b = profiles.get_or_create_profile(s, "iron man")
        s.commit()
        assert a.rsn_key == b.rsn_key == "iron man"
        assert b.display_name == "iron man"
        assert len(profiles.list_profiles(s)) == 1


def test_overrides_and_ironman(session_factory):
    with session_factory() as s:
        profiles.get_or_create_profile(s, "A b")
        profiles.set_item_override(s, "a b", 5, True)
        profiles.set_item_override(s, "a b", 6, True)
        profiles.set_item_override(s, "a b", 6, False)
        profiles.set_rate_override(s, "a b", "Zulrah", RateOverride(10.0, None))
        profiles.set_rate_override(s, "a b", "Zulrah", RateOverride(12.0, 1.0))
        profiles.set_rate_override(s, "a b", "Vorkath", RateOverride(None, 2.0))
        profiles.set_rate_override(s, "a b", "Vorkath", None)
        profiles.set_ironman(s, "a b", True)
        s.commit()
        assert profiles.item_overrides(s, "a b") == frozenset({5})
        assert profiles.rate_overrides(s, "a b") == {"Zulrah": RateOverride(12.0, 1.0)}
        assert s.get(models.Profile, "a b").is_ironman is True


def test_error_null_is_not_an_error():
    assert fetch({**OK, "error": None}) == TempleLog(total=2, items={25624: 1, 29895: 3})
    inner = {"data": {**OK["data"], "error": ""}}
    assert fetch(inner) == TempleLog(total=2, items={25624: 1, 29895: 3})


def test_error_still_raised_when_truthy():
    with pytest.raises(TempleError, match="boom"):
        fetch({"error": "boom", "data": OK["data"]})


@respx.mock
def test_global_cap_refuses_beyond_limit(session_factory, clock):
    svc = SyncService(
        session_factory, Settings(database_path="x", max_concurrent_syncs=2), clock=clock
    )
    assert svc.try_begin("a") == "started"
    assert svc.try_begin("b") == "started"
    assert svc.try_begin("c") == "busy"
    assert svc.begin("c") is False
    assert svc.try_begin("a") == "inflight"
    svc.release("a")
    assert svc.try_begin("c") == "started"
    # a busy refusal does not stamp the cooldown, so it can start once capacity frees up
    svc.release("b")
    assert svc.try_begin("d") == "started"


def test_default_cap_is_four(session_factory, clock):
    svc = SyncService(session_factory, Settings(database_path="x"), clock=clock)
    assert [svc.try_begin(f"k{i}") for i in range(5)] == ["started"] * 4 + ["busy"]


def test_stale_in_flight_mark_expires(svc, clock):
    assert svc.begin("iron man")  # run() never happens
    assert svc.status("iron man").syncing is True
    clock.advance(seconds=29)
    assert svc.status("iron man").syncing is True
    clock.advance(seconds=2)  # older than 2x the 15 s Temple timeout
    assert svc.status("iron man").syncing is False
    clock.advance(seconds=60)  # past the cooldown too
    assert svc.begin("iron man") is True
