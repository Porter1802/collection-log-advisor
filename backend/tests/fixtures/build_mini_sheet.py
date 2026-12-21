"""Build the committed mini fixture from the full sheet export.

Usage: python build_mini_sheet.py FULL.xlsx OUT.xlsx

FULL.xlsx is the author's complete sheet and must never be committed; only the
small OUT.xlsx produced here is.
"""

import sys

import openpyxl

KEEP = {1, 3, 4, 93, 121, 131, 139}


def build(full: str, out: str) -> None:
    src = openpyxl.load_workbook(full, data_only=True)
    dst = openpyxl.Workbook()
    dst.remove(dst.active)

    def rows_of(tab: str) -> list[tuple]:
        return [tuple(r) for r in src[tab].iter_rows(values_only=True)]

    def emit(tab: str, rows: list[tuple]) -> None:
        ws = dst.create_sheet(tab)
        for r in rows:
            ws.append(list(r))

    def idx(v) -> int | None:
        return int(v) if isinstance(v, int | float) and not isinstance(v, bool) else None

    details = rows_of("Activity details")
    emit("Activity details", [details[0]] + [r for r in details[1:] if idx(r[0]) in KEEP])

    amap = rows_of("Activity map")
    map_rows = [r for r in amap[1:] if idx(r[0]) in KEEP]
    emit("Activity map", [amap[0]] + map_rows)

    items = {idx(r[2]) for r in map_rows}
    slots = rows_of("List of log slots")
    emit(
        "List of log slots",
        [slots[0], slots[1]] + [r for r in slots[2:] if idx(r[0]) in items],
    )

    log = rows_of("Change log and credits")
    emit("Change log and credits", [log[0][:2], log[1][:2]])

    acts = rows_of("List of activities")
    emit(
        "List of activities",
        [(acts[0][0], acts[0][1], acts[0][14])]
        + [(r[0], r[1], r[14]) for r in acts[1:] if idx(r[0]) in KEEP],
    )
    dst.save(out)


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
