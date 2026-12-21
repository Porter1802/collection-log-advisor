from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    sheet_id: str = "1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE"
    sheet_refresh_cron: str = "0 4 * * *"
    temple_cache_minutes: int = 15
    temple_cooldown_seconds: int = 60
    database_path: str = "/data/app.db"
    dataset_keep: int = 5
    sheet_xlsx_path: str | None = None
    temple_base_url: str = "https://templeosrs.com"
    static_dir: str = "/app/static"


@lru_cache
def get_settings() -> Settings:
    return Settings()
