"""TempleOSRS collection log client (spec section 8)."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import quote_plus

import httpx

USER_AGENT = "collection-log-advisor (self-hosted)"
TIMEOUT_SECONDS = 15


class TempleError(Exception):
    """The message is the user-facing reason."""


@dataclass(frozen=True, slots=True)
class TempleLog:
    total: int
    items: dict[int, int]
    dates: dict[int, int] = field(default_factory=dict)  # item id -> unix seconds


@dataclass(frozen=True, slots=True)
class TempleStats:
    levels: dict[str, int]  # skill name -> level
    kc: dict[str, int]  # Temple's boss / clue name -> count


def temple_url(base: str, rsn_display: str) -> str:
    player = quote_plus(rsn_display.strip())
    return (
        f"{base.rstrip('/')}/api/collection-log/player_collection_log.php"
        f"?player={player}&categories=all&onlyitems=1&dateformat=unix"
    )


def default_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})


def _error_text(err: object) -> str:
    if isinstance(err, dict):
        msg = err.get("Message") or err.get("message")
        return str(msg) if msg else str(err)
    return str(err)


def _int(v: object) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise ValueError
    return int(v)


def _unix(v: object) -> int | None:
    """Obtained date as unix seconds. Accepts the unix form and "YYYY-MM-DD HH:MM:SS" (read as UTC)."""
    if isinstance(v, bool) or v is None:
        return None
    try:
        return int(v)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        pass
    try:
        return int(datetime.fromisoformat(str(v)).replace(tzinfo=timezone.utc).timestamp())
    except ValueError:
        return None


# player_stats keys that are not a boss or clue count
_NOT_KC = {"info", "date", "Overall", "Collections"}


def fetch_temple_stats(client: httpx.Client, base: str, rsn_display: str) -> TempleStats | None:
    """Levels and boss counts. Extra information only, so any problem returns None."""
    player = quote_plus(rsn_display.strip())
    try:
        resp = client.get(f"{base.rstrip('/')}/api/player_stats.php?player={player}&bosses=1")
        data = resp.json()["data"] if resp.status_code == 200 else None
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    levels: dict[str, int] = {}
    kc: dict[str, int] = {}
    for k, v in data.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        if k.endswith("_level"):
            levels[k.removesuffix("_level")] = int(v)
        elif not k.endswith(("_rank", "_ehp", "_ehb")) and k not in _NOT_KC:
            kc[k] = int(v)
    levels.pop("Overall", None)
    if not levels:
        return None
    # a skill's own key holds its xp, not a count
    return TempleStats(levels, {k: v for k, v in kc.items() if k not in levels})


def fetch_temple_log(client: httpx.Client, base: str, rsn_display: str) -> TempleLog:
    try:
        resp = client.get(temple_url(base, rsn_display))
    except httpx.HTTPError as exc:
        raise TempleError(f"Temple request failed: {str(exc) or type(exc).__name__}") from exc
    try:
        payload = resp.json()
    except ValueError:
        payload = None
    # Error payloads carry the useful reason even on non-200 statuses.
    if isinstance(payload, dict):
        if payload.get("error"):
            raise TempleError(_error_text(payload["error"]))
        inner = payload.get("data")
        if isinstance(inner, dict) and inner.get("error"):
            raise TempleError(_error_text(inner["error"]))
    if resp.status_code != 200:
        raise TempleError(f"Temple request failed: HTTP {resp.status_code}")
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise TempleError("Unexpected Temple response")
    data = payload["data"]
    raw_items = data.get("items")
    if not isinstance(raw_items, list):
        raise TempleError("Unexpected Temple response")
    try:
        items: dict[int, int] = {}
        dates: dict[int, int] = {}
        for entry in raw_items:
            item_id = _int(entry["id"])
            items[item_id] = _int(entry.get("count", 1))
            when = _unix(entry.get("date"))
            if when is not None:
                dates[item_id] = when
        total = _int(data.get("total_collections_finished", len(items)))
    except (KeyError, TypeError, ValueError, AttributeError):
        raise TempleError("Unexpected Temple response") from None
    return TempleLog(total=total, items=items, dates=dates)
