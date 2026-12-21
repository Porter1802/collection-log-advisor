"""TempleOSRS collection log client (spec section 8)."""

from dataclasses import dataclass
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


def temple_url(base: str, rsn_display: str) -> str:
    player = quote_plus(rsn_display.strip())
    return (
        f"{base.rstrip('/')}/api/collection-log/player_collection_log.php"
        f"?player={player}&categories=all&onlyitems=1"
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
        for entry in raw_items:
            items[_int(entry["id"])] = _int(entry.get("count", 1))
        total = _int(data.get("total_collections_finished", len(items)))
    except (KeyError, TypeError, ValueError, AttributeError):
        raise TempleError("Unexpected Temple response") from None
    return TempleLog(total=total, items=items)
