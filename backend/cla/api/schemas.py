"""Response and request models. Response models mirror the engine dataclasses
field for field (snake_case); build them with `model_validate(obj)`."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal["neither", "independent", "exact", "exact_independent"]


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AttemptOut(_Out):
    started_at: datetime
    finished_at: datetime | None
    ok: bool | None
    error: str | None


class DatasetOut(BaseModel):
    dataset_id: int | None
    sheet_id: str
    version: str | None
    date: str | None
    fetched_at: datetime | None
    active: bool
    last_attempt: AttemptOut | None
    refreshing: bool


class RefreshOut(BaseModel):
    attempt_id: int


class SyncStatusOut(_Out):
    state: Literal["fresh", "fallback", "never"]
    synced_at: datetime | None
    error: str | None
    syncing: bool


class ProfileOut(BaseModel):
    rsn_key: str
    display_name: str
    is_ironman: bool
    sync: SyncStatusOut


class KnownRsnOut(_Out):
    rsn_key: str
    display_name: str
    is_ironman: bool
    last_viewed_at: datetime | None


class ActivityResultOut(_Out):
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
    difficulty: int | None
    slots_left: int
    slots_total: int
    pct_complete: float
    tags: list[str]
    # filled in by the RSN routes
    hidden: bool = False
    goal: bool = False
    blocked: list[str] = []


class ItemDetailOut(_Out):
    item_id: int
    name: str
    category: Category
    k: float
    difficulty: int
    state: Literal["completed", "active", "locked"]
    requires_previous: bool
    done_towards: float
    done_is_manual: bool
    completion_pct: float | None = None
    price: int | None = None
    goal: bool = False


class ActivityDetailOut(_Out):
    result: ActivityResultOut
    items: list[ItemDetailOut]
    default_cph: float | None
    default_extra_hours: float
    notes: str
    source: str


class DifficultyStatOut(_Out):
    difficulty: int
    count: int
    completed: int
    cum_count: int
    cum_completed: int


class StatsOut(_Out):
    completed: int
    total: int
    by_difficulty: list[DifficultyStatOut]


class SlotRowOut(_Out):
    item_id: int
    name: str
    difficulty: int
    completed: bool
    source: Literal["temple", "override"] | None
    overridden: bool
    activity_count: int
    hours: float | None
    activities: list[str]
    locked: bool
    tabs: list[str] = []
    completion_pct: float | None = None
    price: int | None = None
    goal: bool = False
    blocked: bool = False
    obtained_at: datetime | None = None


class RateOverrideIn(BaseModel):
    cph: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    extra_hours: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class SettingsIn(BaseModel):
    is_ironman: bool


class RateOrphanOut(BaseModel):
    activity_name: str
    cph: float | None
    extra_hours: float | None


class ItemOrphanOut(BaseModel):
    item_id: int


class OrphansOut(BaseModel):
    rates: list[RateOrphanOut]
    items: list[ItemOrphanOut]


class PickOut(_Out):
    kind: Literal["quick", "catchup", "rare", "goal"]
    activity: str
    item_id: int
    item_name: str
    hours: float
    chance: float
    share: float
    any_slot: bool
    completion_pct: float | None
    slots_left: int
    note: str
    expected: float


class PicksOut(_Out):
    hours: float
    has_completion: bool
    quick: list[PickOut]
    catchup: list[PickOut]
    rare: list[PickOut]
    goals: list[PickOut]


class HiddenOut(BaseModel):
    hidden: list[str]
    blocked: dict[str, list[str]]


class ProgressIn(BaseModel):
    activity: str
    item_id: int
    done: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class QuestsIn(BaseModel):
    missing: list[str] = Field(max_length=500)


class QuestsOut(BaseModel):
    quests: list[str]
    missing: list[str]


class DropOut(BaseModel):
    item_id: int
    name: str
    at: datetime
    completion_pct: float | None


class MonthOut(BaseModel):
    month: str
    count: int


class DropsOut(BaseModel):
    tracked_since: datetime | None
    week: int
    month: int
    year: int
    months: list[MonthOut]
    recent: list[DropOut]


class CompareSlotOut(BaseModel):
    item_id: int
    name: str
    hours: float | None
    activity: str | None
    completion_pct: float | None


class CompareOut(BaseModel):
    me: str
    them: str
    my_total: int
    their_total: int
    both: int
    total: int
    only_them: list[CompareSlotOut]
    only_me: list[CompareSlotOut]


class ReferenceOut(BaseModel):
    completion_count: int
    completion_updated_at: datetime | None
    wiki_fetched_at: datetime | None
    prices_fetched_at: datetime | None
    errors: dict[str, str]
