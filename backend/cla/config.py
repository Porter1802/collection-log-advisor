from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    sheet_id: str = "1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE"
    sheet_refresh_cron: str = "0 4 * * *"
    temple_cache_minutes: int = Field(default=15, ge=0)
    temple_cooldown_seconds: int = Field(default=60, ge=10)
    refresh_min_interval_seconds: int = Field(default=300, ge=0)
    refresh_retry_interval_seconds: int = Field(default=30, ge=0)
    max_concurrent_syncs: int = Field(default=4, ge=1)
    database_path: str = "/data/app.db"
    dataset_keep: int = Field(default=5, ge=1)
    sheet_xlsx_path: str | None = None
    temple_base_url: str = "https://templeosrs.com"
    static_dir: str = "/app/static"
    # Wiki percentages, item names, log tabs, prices and icons. Off = no requests to those sites.
    reference_enabled: bool = True
    wiki_api_url: str = "https://oldschool.runescape.wiki/api.php"
    prices_url: str = "https://prices.runescape.wiki/api/v2/osrs/latest"
    icon_url: str = "https://static.runelite.net/cache/item/icon/{item_id}.png"


@lru_cache
def get_settings() -> Settings:
    return Settings()
