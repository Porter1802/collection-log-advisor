from cla.config import Settings, get_settings


def test_defaults():
    s = Settings()
    assert s.sheet_refresh_cron == "0 4 * * *" and s.temple_cache_minutes == 15
    assert s.temple_cooldown_seconds == 60 and s.dataset_keep == 5
    assert s.temple_base_url == "https://templeosrs.com" and s.sheet_xlsx_path is None
    assert s.sheet_id == "1leQSz5gJdO1IqjVuSVpIvpQIA0P6ah18DMR8otnojuE"
    assert s.database_path == "/data/app.db" and s.static_dir == "/app/static"


def test_env_override_and_cache(monkeypatch):
    monkeypatch.setenv("DATASET_KEEP", "9")
    assert Settings().dataset_keep == 9
    get_settings.cache_clear()
    assert get_settings() is get_settings()
    get_settings.cache_clear()


import pytest
from pydantic import ValidationError


@pytest.mark.parametrize(
    "field,bad,good",
    [
        ("temple_cooldown_seconds", 9, 10),
        ("dataset_keep", 0, 1),
        ("temple_cache_minutes", -1, 0),
    ],
)
def test_setting_bounds(field, bad, good):
    with pytest.raises(ValidationError):
        Settings(**{field: bad})
    assert getattr(Settings(**{field: good}), field) == good
