"""Parse the sheet's xlsx export into a Dataset, collecting every problem."""

import io
import math
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

import openpyxl

from cla.engine.model import Activity, Dataset, MapRow, Slot
from cla.importer.headers import (
    HEADERS,
    OPTIONAL_FIELDS,
    REQUIRED_TABS,
    TAB_CHANGELOG,
    TAB_DETAILS,
    TAB_MAP,
    TAB_SLOTS,
)


class SheetFormatError(Exception):
    def __init__(self, reasons: list[str]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def _blank(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _number(v: Any) -> float | None:
    if isinstance(v, bool) or not isinstance(v, int | float):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _pos_int(v: Any) -> int | None:
    f = _number(v)
    if f is None or f != int(f) or f < 1:
        return None
    return int(f)


def _norm(s: Any) -> str:
    return str(s).strip().casefold() if s is not None else ""


class _Tab:
    """Rows of one tab with header-resolved columns and error collection."""

    def __init__(self, name: str, rows: list[tuple], errors: list[str]) -> None:
        self.name = name
        self.errors = errors
        self.rows = rows
        self.cols: dict[str, int] = {}
        header = [_norm(c) for c in rows[0]] if rows else []
        for fld, aliases in HEADERS[name].items():
            wanted = [_norm(a) for a in aliases]
            pos = next((i for i, h in enumerate(header) if h in wanted), None)
            if pos is None:
                if fld not in OPTIONAL_FIELDS.get(name, set()):
                    errors.append(f"{name}: missing header '{aliases[0]}'")
            else:
                self.cols[fld] = pos
        self.ok = all(
            f in self.cols
            for f in HEADERS[name]
            if f not in OPTIONAL_FIELDS.get(name, set())
        )

    def get(self, row: tuple, fld: str) -> Any:
        pos = self.cols.get(fld)
        if pos is None or pos >= len(row):
            return None
        return row[pos]

    def err(self, rownum: int, msg: str) -> None:
        self.errors.append(f"{self.name} row {rownum}: {msg}")

    def data_rows(self, key: str, skip_subheader: bool = False) -> Iterator[tuple[int, tuple]]:
        """Yield (sheet row number, row) for every non-blank row.

        Fully blank rows are skipped. A row with a blank key but other content
        is reported (it would otherwise be silently dropped) and skipped. With
        skip_subheader, such a row directly under the header is skipped
        without error (the slots tab has one).
        """
        label = HEADERS[self.name][key][0]
        for i, row in enumerate(self.rows[1:], start=2):
            if all(_blank(c) for c in row):
                continue
            if _blank(self.get(row, key)):
                if not (skip_subheader and i == 2):
                    self.err(i, f"{label} is blank")
                continue
            yield i, row


def _load_rows(wb: Any, tab: str) -> list[tuple]:
    actual = {_norm(n): n for n in wb.sheetnames}[_norm(tab)]
    return [tuple(r) for r in wb[actual].iter_rows(values_only=True)]


def _iso_date(v: Any) -> str | None:
    if _blank(v):
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return str(v).strip()


def parse_workbook(data: bytes) -> Dataset:
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # not an xlsx at all
        raise SheetFormatError([f"file is not a readable xlsx workbook: {exc}"]) from exc

    errors: list[str] = []
    present = {_norm(n) for n in wb.sheetnames}
    for tab in REQUIRED_TABS:
        if _norm(tab) not in present:
            errors.append(f"missing tab '{tab}'")
    if errors:
        raise SheetFormatError(errors)

    # Version and date
    change = _load_rows(wb, TAB_CHANGELOG)
    a2 = change[1][0] if len(change) > 1 and change[1] else None
    if _blank(a2):
        errors.append(f"{TAB_CHANGELOG} row 2: version in column A is blank")
        version = ""
    else:
        version = str(a2).strip()
    date_iso = _iso_date(change[1][1] if len(change) > 1 and len(change[1]) > 1 else None)

    details = _Tab(TAB_DETAILS, _load_rows(wb, TAB_DETAILS), errors)
    amap = _Tab(TAB_MAP, _load_rows(wb, TAB_MAP), errors)
    slots_tab = _Tab(TAB_SLOTS, _load_rows(wb, TAB_SLOTS), errors)
    if not (details.ok and amap.ok and slots_tab.ok):
        wb.close()
        raise SheetFormatError(errors)

    # Activity details
    activities: list[Activity] = []
    seen_idx: set[int] = set()
    seen_names: set[str] = set()
    for rn, row in details.data_rows("idx"):
        idx = _pos_int(details.get(row, "idx"))
        if idx is None:
            details.err(rn, f"Index {details.get(row, 'idx')!r} is not a positive integer")
            continue
        if idx in seen_idx:
            details.err(rn, f"duplicate activity index {idx}")
        seen_idx.add(idx)
        nm = details.get(row, "name")
        if _blank(nm) or not isinstance(nm, str):
            details.err(rn, f"Activity name is blank (activity {idx})")
            continue
        name = nm.strip()
        if name in seen_names:
            details.err(rn, f"duplicate activity name {name!r}")
        seen_names.add(name)

        cphs: list[float | None] = []
        for fld, label in (("cph_main", "Completions/hr (main)"), ("cph_iron", "Completions/hr (iron)")):
            v = details.get(row, fld)
            if _blank(v):
                cphs.append(None)
                continue
            f = _number(v)
            if f is None or f < 0:
                details.err(rn, f"{label} {v!r} must be a number >= 0 or blank")
                cphs.append(None)
            else:
                cphs.append(f)
        ev = details.get(row, "extra_hours")
        if _blank(ev):
            extra = 0.0
        else:
            f = _number(ev)
            if f is None or f < 0:
                details.err(rn, f"Extra time to first completion (hours) {ev!r} must be a number >= 0")
                extra = 0.0
            else:
                extra = f
        tags_raw = details.get(row, "tags")
        tags = (
            tuple(t.strip() for t in str(tags_raw).split(",") if t.strip())
            if not _blank(tags_raw)
            else ()
        )
        notes = details.get(row, "notes")
        source = details.get(row, "source")
        activities.append(
            Activity(
                idx=idx,
                name=name,
                cph_main=cphs[0],
                cph_iron=cphs[1],
                extra_hours=extra,
                tags=tags,
                notes="" if _blank(notes) else str(notes),
                source="" if _blank(source) else str(source),
            )
        )

    # Slots
    slots: dict[int, Slot] = {}
    for rn, row in slots_tab.data_rows("item_id", skip_subheader=True):
        item = _pos_int(slots_tab.get(row, "item_id"))
        if item is None:
            slots_tab.err(rn, f"Item ID {slots_tab.get(row, 'item_id')!r} is not a positive integer")
            continue
        nm = slots_tab.get(row, "name")
        if _blank(nm):
            slots_tab.err(rn, f"Slot name is blank (item {item})")
            continue
        dv = slots_tab.get(row, "difficulty")
        diff = _pos_int(dv)
        if diff is None or diff > 10:
            slots_tab.err(rn, f"Slot Difficulty {dv!r} must be an integer from 1 to 10 (item {item})")
            continue
        if item in slots:
            slots_tab.err(rn, f"duplicate item {item}")
            continue
        slots[item] = Slot(item_id=item, name=str(nm).strip(), difficulty=diff)

    # Activity map
    rows: list[MapRow] = []
    for rn, row in amap.data_rows("activity_idx"):
        bad = False
        aidx = _pos_int(amap.get(row, "activity_idx"))
        if aidx is None:
            amap.err(rn, f"Activity index {amap.get(row, 'activity_idx')!r} is not a positive integer")
            bad = True
        item = _pos_int(amap.get(row, "item_id"))
        if _blank(amap.get(row, "item_id")):
            amap.err(rn, "Item ID is blank")
            bad = True
        elif item is None:
            amap.err(rn, f"Item ID {amap.get(row, 'item_id')!r} is not a positive integer")
            bad = True
        flags: dict[str, bool] = {}
        for fld, label in (
            ("requires_previous", "Requires previous"),
            ("exact", "Exact"),
            ("independent", "Independent"),
        ):
            v = amap.get(row, fld)
            if isinstance(v, bool):
                flags[fld] = v
            else:
                amap.err(rn, f"{label} {v!r} must be TRUE or FALSE")
                bad = True
        k = _number(amap.get(row, "drop_rate"))
        if k is None or k < 0:
            amap.err(rn, f"Drop rate (attempts) {amap.get(row, 'drop_rate')!r} must be a number >= 0")
            bad = True
        if bad:
            continue
        assert aidx is not None and item is not None and k is not None
        if aidx not in seen_idx:
            amap.err(rn, f"activity {aidx} not in {TAB_DETAILS}")
            continue
        if item not in slots:
            amap.err(rn, f"item {item} not in {TAB_SLOTS}")
            continue
        rows.append(
            MapRow(
                activity_idx=aidx,
                seq=rn,
                item_id=item,
                requires_previous=flags["requires_previous"],
                exact=flags["exact"],
                independent=flags["independent"],
                drop_rate=k,
            )
        )

    wb.close()
    if errors:
        raise SheetFormatError(errors)
    return Dataset(
        version=version,
        date=date_iso,
        activities=tuple(activities),
        rows=tuple(rows),
        slots=slots,
    )
