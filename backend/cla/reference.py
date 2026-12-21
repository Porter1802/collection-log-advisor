"""Outside reference data: wiki completion percentages, item names and log tabs, prices, icons.

Same rules as the sheet import: check before accepting, keep the last good copy, and never let a
failure here break a page. Everything the app shows from here is optional.
"""

import json
import logging
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx

from cla.config import Settings
from cla.db.models import ReferenceBlob, utcnow
from cla.temple.client import USER_AGENT

log = logging.getLogger(__name__)

COMPLETION_PAGE = "Module:Collection log/completion.json"
ITEMS_PAGE = "Module:Collection log/data.json"
MIN_ENTRIES = 1000
ICON_PAUSE_SECONDS = 0.1
MAX_ICON_BYTES = 100_000
PNG = b"\x89PNG\r\n\x1a\n"


class ReferenceError_(Exception):
    """The message is the user-facing reason."""


@dataclass(frozen=True, slots=True)
class ReferenceData:
    version: int = 0
    completion: Mapping[int, float] = field(default_factory=dict)  # % of WikiSync players
    names: Mapping[int, str] = field(default_factory=dict)
    tabs: Mapping[int, tuple[str, ...]] = field(default_factory=dict)
    prices: Mapping[int, int] = field(default_factory=dict)
    completion_updated_at: datetime | None = None  # when the wiki last edited the percentages
    wiki_fetched_at: datetime | None = None
    prices_fetched_at: datetime | None = None


def parse_wiki(payload: object, previous_count: int = 0) -> tuple[dict, datetime]:
    """Validate the two wiki pages. Returns (blob, time the percentages were last edited)."""
    try:
        pages = {p["title"]: p["revisions"][0] for p in payload["query"]["pages"]}  # type: ignore[index]
        comp_rev, items_rev = pages[COMPLETION_PAGE], pages[ITEMS_PAGE]
        comp_raw = json.loads(comp_rev["slots"]["main"]["content"])
        items_raw = json.loads(items_rev["slots"]["main"]["content"])
        edited = datetime.fromisoformat(comp_rev["timestamp"])
        completion = {str(int(k)): float(v) for k, v in comp_raw.items()}
        items = {
            str(int(e["id"])): {"name": str(e["name"]), "tabs": [str(t) for t in e["tabs"]]}
            for e in items_raw
        }
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        raise ReferenceError_("The wiki's collection log data has changed shape") from exc
    if not all(0 <= v <= 100 for v in completion.values()):
        raise ReferenceError_("The wiki's percentages are out of range")
    if min(len(completion), len(items)) < max(MIN_ENTRIES, previous_count * 0.9):
        raise ReferenceError_("The wiki's collection log data looks cut short")
    return {"completion": completion, "items": items}, edited


def parse_prices(payload: object) -> dict[str, int]:
    try:
        rows = payload["data"].items()  # type: ignore[index]
        out = {}
        for item_id, p in rows:
            sides = [v for v in (p.get("high"), p.get("low")) if isinstance(v, (int, float)) and v > 0]
            if sides:
                out[str(int(item_id))] = round(sum(sides) / len(sides))
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ReferenceError_("The price data has changed shape") from exc
    if len(out) < MIN_ENTRIES:
        raise ReferenceError_("The price data looks cut short")
    return out


def _client() -> httpx.Client:
    return httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


class ReferenceService:
    def __init__(
        self,
        session_factory,
        settings: Settings,
        client_factory: Callable[[], httpx.Client] = _client,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._sf = session_factory
        self._settings = settings
        self._client_factory = client_factory
        self._sleep = sleep
        self._running = threading.Lock()
        self._stop = threading.Event()
        self.icon_dir = Path(settings.database_path).parent / "icons"
        self.errors: dict[str, str] = {}
        self.data = ReferenceData()
        self._reload()

    # ---- stored copy ----

    def _reload(self) -> None:
        with self._sf() as s:
            wiki, prices = s.get(ReferenceBlob, "wiki"), s.get(ReferenceBlob, "prices")
        items = wiki.data["items"] if wiki else {}
        self.data = ReferenceData(
            version=self.data.version + 1,
            completion={int(k): v for k, v in wiki.data["completion"].items()} if wiki else {},
            names={int(k): v["name"] for k, v in items.items()},
            tabs={int(k): tuple(v["tabs"]) for k, v in items.items()},
            prices={int(k): v for k, v in prices.data.items()} if prices else {},
            completion_updated_at=wiki.source_at if wiki else None,
            wiki_fetched_at=wiki.fetched_at if wiki else None,
            prices_fetched_at=prices.fetched_at if prices else None,
        )

    def _store(self, key: str, data: dict, source_at: datetime | None) -> None:
        with self._sf() as s:
            s.merge(ReferenceBlob(key=key, data=data, source_at=source_at, fetched_at=utcnow()))
            s.commit()

    # ---- fetching ----

    def _attempt(self, key: str, fn: Callable[[httpx.Client], None]) -> None:
        """Run one fetch. A failure is recorded and the previous copy stays in use."""
        try:
            with self._client_factory() as c:
                fn(c)
            self.errors.pop(key, None)
        except ReferenceError_ as exc:
            self.errors[key] = str(exc)
            log.warning("%s refresh rejected: %s", key, exc)
        except Exception as exc:  # noqa: BLE001
            self.errors[key] = f"Could not be reached ({type(exc).__name__})"
            log.warning("%s refresh failed: %s", key, exc)

    def _fetch_wiki(self, c: httpx.Client) -> None:
        r = c.get(
            self._settings.wiki_api_url,
            params={
                "action": "query", "prop": "revisions", "rvprop": "content|timestamp",
                "rvslots": "main", "titles": f"{COMPLETION_PAGE}|{ITEMS_PAGE}",
                "format": "json", "formatversion": "2",
            },
        )
        r.raise_for_status()
        blob, edited = parse_wiki(r.json(), len(self.data.completion))
        self._store("wiki", blob, edited)

    def _fetch_prices(self, c: httpx.Client) -> None:
        r = c.get(self._settings.prices_url)
        r.raise_for_status()
        self._store("prices", parse_prices(r.json()), None)

    def _fetch_icons(self, c: httpx.Client) -> None:
        """Save each missing log icon once, slowly, so pages don't hotlink someone else's site."""
        self.icon_dir.mkdir(parents=True, exist_ok=True)
        failures = 0
        for item_id in list(self.data.names):
            path = self.icon_path(item_id)
            if path.exists():
                continue
            if self._stop.is_set() or failures >= 20:
                return
            try:
                r = c.get(self.icon_source(item_id))
                if r.status_code == 200 and r.content.startswith(PNG) and len(r.content) <= MAX_ICON_BYTES:
                    tmp = path.with_suffix(".tmp")
                    tmp.write_bytes(r.content)
                    tmp.replace(path)
                else:
                    failures += 1
            except httpx.HTTPError:
                failures += 1
            self._sleep(ICON_PAUSE_SECONDS)

    def refresh(self, icons: bool = True) -> None:
        if not self._settings.reference_enabled or not self._running.acquire(blocking=False):
            return
        try:
            self._attempt("wiki", self._fetch_wiki)
            self._attempt("prices", self._fetch_prices)
            self._reload()
            if icons:
                self._attempt("icons", self._fetch_icons)
        finally:
            self._running.release()

    def refresh_prices(self) -> None:
        if self._settings.reference_enabled:
            self._attempt("prices", self._fetch_prices)
            self._reload()

    def refresh_async(self) -> None:
        threading.Thread(target=self.refresh, daemon=True).start()

    def close(self) -> None:
        self._stop.set()

    # ---- icons ----

    @property
    def enabled(self) -> bool:
        return self._settings.reference_enabled

    def icon_path(self, item_id: int) -> Path:
        return self.icon_dir / f"{int(item_id)}.png"

    def icon_source(self, item_id: int) -> str:
        return self._settings.icon_url.format(item_id=int(item_id))
