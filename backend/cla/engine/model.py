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

    @property
    def discouraged(self) -> bool:
        """The sheet's author advises against doing this one."""
        return self.notes.strip().lower().startswith(("not recommended", "don't"))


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
    _variants: dict[int, frozenset[int]] = field(init=False, repr=False, compare=False)
    _proof: dict[int, frozenset[int]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        grouped: dict[int, list[MapRow]] = {}
        for row in self.rows:
            grouped.setdefault(row.activity_idx, []).append(row)
        by_activity = {
            idx: tuple(sorted(rs, key=lambda r: r.seq)) for idx, rs in grouped.items()
        }
        object.__setattr__(self, "_by_activity", by_activity)
        object.__setattr__(self, "_by_name", {a.name: a for a in self.activities})

        items = {idx: frozenset(r.item_id for r in rs) for idx, rs in by_activity.items()}
        sources: dict[int, set[int]] = {}
        for idx, ids in items.items():
            for i in ids:
                sources.setdefault(i, set()).add(idx)
        # Variants: same content at another size or level (raid modes), i.e. mostly the same slots.
        variants = {
            idx: frozenset(
                other
                for other in {o for i in ids for o in sources[i]} - {idx}
                if len(ids & items[other]) * 2 >= len(ids | items[other])
            )
            for idx, ids in items.items()
        }
        proof = {
            idx: frozenset(i for i in ids if sources[i] <= variants[idx] | {idx})
            for idx, ids in items.items()
        }
        object.__setattr__(self, "_variants", variants)
        object.__setattr__(self, "_proof", proof)

    def activity_by_name(self, name: str) -> Activity | None:
        return self._by_name.get(name)

    def rows_for(self, idx: int) -> tuple[MapRow, ...]:
        return self._by_activity.get(idx, ())

    def variants(self, idx: int) -> frozenset[str]:
        """Names of activities that are the same content at another size or level."""
        ids = self._variants.get(idx, frozenset())
        return frozenset(a.name for a in self.activities if a.idx in ids)

    def proof_items(self, idx: int) -> frozenset[int]:
        """Slots that can only come from this activity or a variant of it."""
        return self._proof.get(idx, frozenset())


@dataclass(frozen=True, slots=True)
class RateOverride:
    cph: float | None
    extra_hours: float | None


@dataclass(frozen=True, slots=True)
class PlayerState:
    completed: frozenset[int]
    ironman: bool
    rate_overrides: Mapping[str, RateOverride]
    # (activity name, item id) -> completions the player says they've done towards that slot
    progress: Mapping[tuple[str, int], float] = field(default_factory=dict)
    # activity name -> total completions known from Temple
    completions: Mapping[str, float] = field(default_factory=dict)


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
    difficulty: int | None
    slots_left: int
    slots_total: int
    pct_complete: float
    tags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ItemDetail:
    item_id: int
    name: str
    category: Literal["neither", "independent", "exact", "exact_independent"]
    k: float
    difficulty: int
    state: Literal["completed", "active", "locked"]
    requires_previous: bool
    done_towards: float = 0.0
    done_is_manual: bool = False


@dataclass(frozen=True, slots=True)
class SlotOption:
    """One way to get an outstanding slot."""

    item_id: int
    activity: str
    activity_idx: int
    hours: float | None
    completions: float  # expected, or left to do for a fixed count
    fixed: bool
    locked: bool  # an earlier tier is still outstanding (its time is included)
    before: float = 0.0  # the part of `completions` spent on earlier tiers


@dataclass(frozen=True, slots=True)
class Pick:
    kind: Literal["quick", "catchup", "rare", "goal"]
    activity: str
    item_id: int
    item_name: str
    hours: float
    chance: float  # of this slot (or of any new slot, if any_slot) within the session
    share: float  # part of the expected work a session covers, 0..1
    any_slot: bool
    completion_pct: float | None
    slots_left: int
    note: str = ""  # the sheet's own note on the activity
    expected: float = 0.0  # new slots of any kind the session should give on average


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
    hours: float | None = None  # expected time by the quickest route; None if owned or unknown
    activities: tuple[str, ...] = ()  # outstanding slots only, quickest first
    locked: bool = False
