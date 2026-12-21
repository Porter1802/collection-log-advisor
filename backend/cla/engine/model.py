from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True, slots=True)
class Activity:
    idx: int
    name: str
    cph_main: float | None
    cph_iron: float | None
    extra_hours: float
    tags: tuple[str, ...]
    notes: str
    source: str


@dataclass(frozen=True, slots=True)
class MapRow:
    activity_idx: int
    seq: int
    item_id: int
    requires_previous: bool
    exact: bool
    independent: bool
    drop_rate: float

    @property
    def category(self) -> Literal["neither", "independent", "exact", "exact_independent"]:
        if self.exact and self.independent:
            return "exact_independent"
        if self.exact:
            return "exact"
        if self.independent:
            return "independent"
        return "neither"


@dataclass(frozen=True, slots=True)
class Slot:
    item_id: int
    name: str
    difficulty: int


@dataclass(frozen=True, slots=True)
class Dataset:
    version: str
    date: str | None
    activities: tuple[Activity, ...]
    rows: tuple[MapRow, ...]
    slots: Mapping[int, Slot]
    _by_activity: dict[int, tuple[MapRow, ...]] = field(init=False, repr=False, compare=False)
    _by_name: dict[str, Activity] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        grouped: dict[int, list[MapRow]] = {}
        for row in self.rows:
            grouped.setdefault(row.activity_idx, []).append(row)
        by_activity = {
            idx: tuple(sorted(rs, key=lambda r: r.seq)) for idx, rs in grouped.items()
        }
        object.__setattr__(self, "_by_activity", by_activity)
        object.__setattr__(self, "_by_name", {a.name: a for a in self.activities})

    def activity_by_name(self, name: str) -> Activity | None:
        return self._by_name.get(name)

    def rows_for(self, idx: int) -> tuple[MapRow, ...]:
        return self._by_activity.get(idx, ())


@dataclass(frozen=True, slots=True)
class RateOverride:
    cph: float | None
    extra_hours: float | None


@dataclass(frozen=True, slots=True)
class PlayerState:
    completed: frozenset[int]
    ironman: bool
    rate_overrides: Mapping[str, RateOverride]


@dataclass(frozen=True, slots=True)
class ActivityResult:
    idx: int
    name: str
    cph: float | None
    extra_hours: float
    cph_is_custom: bool
    extra_is_custom: bool
    started: bool
    done: bool
    time_next_hours: float | None
    time_next_sheet_hours: float | None
    fastest_item_id: int | None
    fastest_slot: str | None
    easiest_item_id: int | None
    easiest_slot: str | None
    difficulty: float | None
    slots_left: int
    slots_total: int
    pct_complete: float
    tags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ItemDetail:
    item_id: int
    name: str
    category: Literal["neither", "independent", "exact", "exact_independent"]
    k: float | None
    difficulty: int
    state: Literal["completed", "active", "locked"]
    requires_previous: bool


@dataclass(frozen=True, slots=True)
class ActivityDetail:
    result: ActivityResult
    items: tuple[ItemDetail, ...]
    default_cph: float | None
    default_extra_hours: float
    notes: str
    source: str


@dataclass(frozen=True, slots=True)
class DifficultyStat:
    difficulty: int
    count: int
    completed: int
    cum_count: int
    cum_completed: int


@dataclass(frozen=True, slots=True)
class Stats:
    completed: int
    total: int
    by_difficulty: tuple[DifficultyStat, ...]


@dataclass(frozen=True, slots=True)
class SlotRow:
    item_id: int
    name: str
    difficulty: int
    completed: bool
    source: Literal["temple", "override"] | None
    overridden: bool
    activity_count: int
