"""Builds the engine's view of a player from the database."""

from sqlalchemy.orm import Session

from cla import requirements
from cla.db import profiles
from cla.engine.model import Dataset, PlayerState


def completed_ids(s: Session, key: str) -> frozenset[int]:
    return profiles.completed_ids(profiles.get_log(s, key)) | profiles.item_overrides(s, key)


def load_player(s: Session, key: str, ironman: bool) -> PlayerState:
    stats = profiles.get_stats(s, key)
    return PlayerState(
        completed=completed_ids(s, key),
        ironman=ironman,
        rate_overrides=profiles.rate_overrides(s, key),
        progress=profiles.item_progress(s, key),
        completions=requirements.completions(stats.kc if stats else None),
    )


def unavailable(s: Session, key: str, ds: Dataset) -> tuple[frozenset[str], dict[str, list[str]]]:
    """(activities the player hid, {activity they can't do yet: why})."""
    stats = profiles.get_stats(s, key)
    levels = stats.levels if stats else None
    quests = profiles.missing_quests(s, key)
    blocked = {
        a.name: why for a in ds.activities if (why := requirements.unmet(a.name, levels, quests))
    }
    return profiles.hidden_activities(s, key), blocked
