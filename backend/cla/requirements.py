"""What an activity needs before you can do it.

`requirements.json` holds only requirements confirmed on the OSRS Wiki. An activity that is
not listed is treated as "no known requirement", never as "no requirement".
"""

import json
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path


@lru_cache
def load() -> dict[str, dict]:
    return json.loads((Path(__file__).parent / "requirements.json").read_text("utf-8"))


def gating_quests() -> list[str]:
    return sorted({q for r in load().values() for q in r.get("quests", [])})


def unmet(
    activity: str, levels: Mapping[str, int] | None, missing_quests: frozenset[str]
) -> list[str]:
    """Reasons this player can't do the activity yet, e.g. ["Slayer 85 (you have 71)"].

    Skills are skipped when levels are unknown, so missing data never hides anything.
    """
    r = load().get(activity)
    if r is None:
        return []
    out = [
        f"{skill} {need} (you have {levels[skill]})"
        for skill, need in r.get("skills", {}).items()
        if levels and skill in levels and levels[skill] < need
    ]
    return out + [f"Quest: {q}" for q in r.get("quests", []) if q in missing_quests]


# Temple count names that add up to an activity's completions, for tiered slots earned by count.
_RAID = {
    "Ancient chest (chambers of xeric challenge mode)": ("Chambers of Xeric Challenge Mode",),
    "Fractured archive reward chest (trio)": ("The Fractured Archive",),
    **{
        n: ("Theatre of Blood", "Theatre of Blood Challenge Mode")
        for n in (
            "Theater of blood (4 person team)",
            "Theater of blood hard mode (4 person team)",
        )
    },
    **{
        f"Tombs of amascut reward chests ({lvl})": ("Tombs of Amascut", "Tombs of Amascut Expert")
        for lvl in (150, 300, 500)
    },
}
COUNT_SOURCES: dict[str, tuple[str, ...]] = {
    **_RAID,
    **{
        f"Opening {t} caskets": (f"Clue_{t}",)
        for t in ("beginner", "easy", "medium", "hard", "elite", "master")
    },
}


def completions(kc: Mapping[str, int] | None) -> dict[str, float]:
    """Activity name -> completions, for activities whose count Temple tracks.

    0 and -1 both mean "not on the hiscores" (which have a minimum), so they count as unknown.
    """
    if not kc:
        return {}
    out = {a: float(sum(max(kc.get(k, 0), 0) for k in ks)) for a, ks in COUNT_SOURCES.items()}
    return {a: n for a, n in out.items() if n > 0}
