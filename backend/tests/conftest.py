import io
import os
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import openpyxl
import pytest

from cla.engine.calc import compute_activities
from cla.engine.model import Dataset, PlayerState
from cla.importer.parse import parse_workbook

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def mini_bytes() -> bytes:
    return (FIXTURES / "mini_sheet.xlsx").read_bytes()


@pytest.fixture(scope="session")
def mini_ds(mini_bytes: bytes) -> Dataset:
    return parse_workbook(mini_bytes)


@pytest.fixture(scope="session")
def full_sheet_path() -> Path:
    env = os.environ.get("CLA_FULL_SHEET_XLSX")
    for p in (Path(env) if env else None, FIXTURES / "local" / "full_sheet.xlsx"):
        if p is not None and p.is_file():
            return p
    pytest.skip("full sheet export not available (set CLA_FULL_SHEET_XLSX)")


# ---- mutation helpers: each returns a function bytes -> bytes ----

Mutation = Callable[[bytes], bytes]


def _mutate(fn: Callable[[openpyxl.Workbook], None]) -> Mutation:
    def apply(data: bytes) -> bytes:
        wb = openpyxl.load_workbook(io.BytesIO(data))
        fn(wb)
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()

    return apply


def _col(ws, header: str) -> int:
    for c in ws[1]:
        if str(c.value).strip().casefold() == header.strip().casefold():
            return c.column
    raise KeyError(header)


def _ws(wb, tab: str):
    return wb[next(n for n in wb.sheetnames if n.strip().casefold() == tab.strip().casefold())]


def drop_tab(tab: str) -> Mutation:
    return _mutate(lambda wb: wb.remove(_ws(wb, tab)))


def rename_tab(old: str, new: str) -> Mutation:
    def fn(wb):
        _ws(wb, old).title = new

    return _mutate(fn)


def delete_column(tab: str, header: str) -> Mutation:
    def fn(wb):
        ws = _ws(wb, tab)
        ws.delete_cols(_col(ws, header))

    return _mutate(fn)


def clear_row(tab: str, row: int) -> Mutation:
    def fn(wb):
        ws = _ws(wb, tab)
        for c in ws[row]:
            c.value = None

    return _mutate(fn)


def append_blank_rows(tab: str, n: int = 3) -> Mutation:
    """Add n physically present but empty rows below the data."""

    def fn(wb):
        ws = _ws(wb, tab)
        last = ws.max_row
        for r in range(last + 1, last + n + 1):
            ws.cell(row=r, column=1).number_format = "0.00"  # keeps the row in the file

    return _mutate(fn)


def reverse_map_groups() -> Mutation:
    """Physically reorder Activity map rows across activities (each activity's
    internal order kept)."""

    def fn(wb):
        ws = _ws(wb, "Activity map")
        rows = [[c.value for c in r] for r in ws.iter_rows(min_row=2)]
        groups: dict = {}
        for r in rows:
            groups.setdefault(r[0], []).append(r)
        ordered = [r for k in reversed(list(groups)) for r in groups[k]]
        for i, vals in enumerate(ordered, start=2):
            for j, v in enumerate(vals, start=1):
                ws.cell(row=i, column=j).value = v

    return _mutate(fn)


def rename_header(tab: str, old: str, new: str) -> Mutation:
    def fn(wb):
        ws = _ws(wb, tab)
        ws.cell(row=1, column=_col(ws, old)).value = new

    return _mutate(fn)


def set_cell(tab: str, row: int, header: str, value) -> Mutation:
    """Set the cell at sheet row number `row` under column `header`."""

    def fn(wb):
        ws = _ws(wb, tab)
        ws.cell(row=row, column=_col(ws, header)).value = value

    return _mutate(fn)


# ---- parity ----


def assert_parity(data: bytes, ds: Dataset) -> int:
    """Compare the engine's sheet-method time with the sheet's own column O."""
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    tabs = {n.strip().casefold(): n for n in wb.sheetnames}
    rows = list(wb[tabs["list of activities"]].iter_rows(values_only=True))
    header = [str(c).strip().casefold() if c is not None else "" for c in rows[0]]
    i_idx = header.index("index")
    i_time = header.index("time to next log slot")
    results = {
        r.idx: r
        for r in compute_activities(ds, PlayerState(frozenset(), False, {}))
    }
    checked = 0
    bad: list[str] = []
    for row in rows[1:]:
        if row[i_idx] is None:
            break
        idx = int(row[i_idx])
        sheet = row[i_time]
        res = results[idx]
        if sheet == "Done!":
            if not res.done:
                bad.append(f"{idx} {res.name}: sheet Done!, computed {res.time_next_sheet_hours}")
        else:
            if isinstance(sheet, timedelta):
                hours = sheet.total_seconds() / 3600
            elif isinstance(sheet, int | float):
                hours = float(sheet) * 24  # day fraction
            else:
                bad.append(f"{idx} {res.name}: unexpected sheet value {sheet!r}")
                continue
            got = res.time_next_sheet_hours
            if got is None or abs(got - hours) > 1 / 3600:
                bad.append(f"{idx} {res.name}: sheet {hours!r} h, computed {got!r} h")
        checked += 1
    assert not bad, f"{len(bad)} of {checked} mismatches:\n" + "\n".join(bad)
    assert checked == len(ds.activities)
    return checked


# ---- database fixtures ----

@pytest.fixture
def session_factory(tmp_path):
    from cla.db.session import make_session_factory, run_migrations

    path = str(tmp_path / "test.db")
    run_migrations(path)
    sf = make_session_factory(path)
    yield sf
    sf.kw["bind"].dispose()
