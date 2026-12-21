import pytest

from conftest import (
    append_blank_rows,
    assert_parity,
    clear_row,
    delete_column,
    drop_tab,
    rename_header,
    rename_tab,
    reverse_map_groups,
    set_cell,
)
from cla.importer.parse import SheetFormatError, parse_workbook
from cla.importer.validate import DatasetCounts, content_hash, dataset_counts, validate_dataset


def test_parse_mini(mini_ds):
    assert mini_ds.version == "v 1.4.2" and len(mini_ds.activities) == 7
    assert mini_ds.date == "2026-12-09"
    sire = mini_ds.activity_by_name("Killing abyssal sire (on task)")
    assert sire.idx == 1 and sire.cph_main == 50 and sire.cph_iron == 44
    assert "slayer task" in sire.tags and all(t == t.strip() and t for t in sire.tags)
    assert [r.item_id for r in mini_ds.rows_for(1)][:3] == [13262, 25624, 7979]
    assert mini_ds.slots[25624].name == "Unsired"
    assert mini_ds.rows_for(1)[0].seq == 2
    assert list(mini_ds.slots)[0] == 13262
    assert mini_ds.activity_by_name(
        "Looting skeletons in the ancient cavern (my notes / ancient page)"
    ).extra_hours == 0.2


@pytest.mark.parametrize(
    "mutation, reason_fragment",
    [
        (drop_tab("Activity map"), "missing tab 'Activity map'"),
        (
            rename_header("Activity details", "Completions/hr (main)", "CPH"),
            "Activity details: missing header 'Completions/hr (main)'",
        ),
        (
            set_cell("Activity details", 2, "Completions/hr (main)", "fast"),
            "Activity details row 2",
        ),
        (
            set_cell("Activity map", 2, "Item ID", 999999),
            "Activity map row 2: item 999999 not in List of log slots",
        ),
        (set_cell("Activity map", 2, "Exact", "yes"), "Activity map row 2"),
        (set_cell("Activity map", 2, "Drop rate (attempts)", -1), "Activity map row 2"),
        (set_cell("List of log slots", 3, "Slot Difficulty", 11), "List of log slots row 3"),
        (set_cell("Activity map", 2, "Activity index", 77), "activity 77 not in Activity details"),
        (set_cell("Activity details", 3, "Activity name", "Killing abyssal sire (on task)"), "duplicate activity name"),
    ],
)
def test_rejects(mini_bytes, mutation, reason_fragment):
    with pytest.raises(SheetFormatError) as e:
        parse_workbook(mutation(mini_bytes))
    assert any(reason_fragment in r for r in e.value.reasons), e.value.reasons


def test_accepts_zero_and_fractional_drop_rate(mini_bytes):
    ds = parse_workbook(set_cell("Activity map", 2, "Drop rate (attempts)", 0)(mini_bytes))
    assert ds.rows_for(1)[0].drop_rate == 0
    ds = parse_workbook(set_cell("Activity map", 2, "Drop rate (attempts)", 0.5)(mini_bytes))
    assert ds.rows_for(1)[0].drop_rate == 0.5


def test_blank_cph_and_extra(mini_bytes):
    data = set_cell("Activity details", 2, "Completions/hr (main)", None)(mini_bytes)
    data = set_cell("Activity details", 2, "Extra time to first completion (hours)", None)(data)
    a = parse_workbook(data).activity_by_name("Killing abyssal sire (on task)")
    assert a.cph_main is None and a.extra_hours == 0


def test_errors_collected_together(mini_bytes):
    data = set_cell("Activity details", 2, "Completions/hr (main)", "fast")(mini_bytes)
    data = set_cell("Activity map", 2, "Exact", "yes")(data)
    with pytest.raises(SheetFormatError) as e:
        parse_workbook(data)
    assert len(e.value.reasons) >= 2


def test_validate_truncation(mini_ds):
    prev = DatasetCounts(activities=100, rows=1000, slots=1000)
    assert any("90%" in r for r in validate_dataset(mini_ds, prev))
    assert validate_dataset(mini_ds, None) == []
    assert validate_dataset(mini_ds, dataset_counts(mini_ds)) == []


def test_hash_ignores_row_numbers_and_order(mini_bytes, mini_ds):
    reordered = parse_workbook(reverse_map_groups()(mini_bytes))
    assert [r.activity_idx for r in reordered.rows] != [r.activity_idx for r in mini_ds.rows]
    assert content_hash(reordered) == content_hash(mini_ds)
    assert content_hash(parse_workbook(mini_bytes)) == content_hash(mini_ds)


def test_hash_changes_with_content(mini_bytes, mini_ds):
    changed = parse_workbook(set_cell("Activity map", 2, "Drop rate (attempts)", 2561)(mini_bytes))
    assert content_hash(changed) != content_hash(mini_ds)


def test_tab_and_header_lookup_is_case_and_space_insensitive(mini_bytes, mini_ds):
    data = rename_tab("Activity map", "activity map ")(mini_bytes)
    data = rename_header(
        "Activity details", "Completions/hr (main)", "  completions/HR (main) "
    )(data)
    assert content_hash(parse_workbook(data)) == content_hash(mini_ds)


@pytest.mark.parametrize(
    "mutation, fragment",
    [
        (set_cell("Activity map", 2, "Item ID", True), "Item ID True is not a positive integer"),
        (set_cell("Activity map", 2, "Item ID", 0), "Item ID 0 is not a positive integer"),
        (set_cell("Activity map", 2, "Item ID", 1.5), "Item ID 1.5 is not a positive integer"),
        (set_cell("Activity map", 2, "Item ID", None), "Item ID is blank"),
        (set_cell("Activity map", 2, "Activity index", None), "Activity index is blank"),
        (set_cell("Activity map", 2, "Exact", 1), "Exact 1 must be TRUE or FALSE"),
        (set_cell("Activity details", 3, "Index", 1), "duplicate activity index 1"),
        (set_cell("List of log slots", 4, "Item ID", 13262), "duplicate item 13262"),
        (set_cell("List of log slots", 3, "Slot Difficulty", 0), "Slot Difficulty 0 must be an integer from 1 to 10"),
        (set_cell("Activity details", 2, "Completions/hr (main)", -5), "Completions/hr (main) -5 must be a number >= 0 or blank"),
        (set_cell("Activity details", 2, "Extra time to first completion (hours)", -1), "Extra time to first completion (hours) -1 must be a number >= 0"),
        (set_cell("Activity map", 2, "Drop rate (attempts)", -1), "Drop rate (attempts) -1 must be a number >= 0"),
    ],
)
def test_rejects_with_specific_reason(mini_bytes, mutation, fragment):
    with pytest.raises(SheetFormatError) as e:
        parse_workbook(mutation(mini_bytes))
    assert any(fragment in r for r in e.value.reasons), e.value.reasons


def test_blank_key_mid_table_is_reported_not_truncated(mini_bytes):
    with pytest.raises(SheetFormatError) as e:
        parse_workbook(set_cell("Activity map", 10, "Activity index", None)(mini_bytes))
    assert "Activity map row 10: Activity index is blank" in e.value.reasons


def test_integral_float_ids_accepted(mini_bytes, mini_ds):
    data = set_cell("Activity map", 2, "Item ID", 13262.0)(mini_bytes)
    assert parse_workbook(data).rows_for(1)[0].item_id == 13262


def test_blank_rows_ignored(mini_bytes, mini_ds):
    data = append_blank_rows("Activity map")(append_blank_rows("List of log slots")(mini_bytes))
    ds = parse_workbook(data)
    assert len(ds.rows) == len(mini_ds.rows) and len(ds.slots) == len(mini_ds.slots)


def test_fully_blank_mid_row_is_skipped_not_truncating(mini_bytes, mini_ds):
    ds = parse_workbook(clear_row("Activity map", 10)(mini_bytes))
    assert len(ds.rows) == len(mini_ds.rows) - 1


def test_slots_subheader_skipped(mini_bytes, mini_ds):
    # Row 2 of the slots tab is a sub-header with no Item ID; every referenced
    # slot must still be loaded.
    assert {r.item_id for r in mini_ds.rows} == set(mini_ds.slots)
    import io

    import openpyxl

    ws = openpyxl.load_workbook(io.BytesIO(mini_bytes))["List of log slots"]
    assert ws.cell(row=2, column=1).value is None  # the sub-header
    assert len(mini_ds.slots) == ws.max_row - 2


def test_blank_cph_gives_none(mini_bytes):
    data = set_cell("Activity details", 2, "Completions/hr (iron)", None)(mini_bytes)
    a = parse_workbook(data).activity_by_name("Killing abyssal sire (on task)")
    assert a.cph_iron is None and a.cph_main == 50


def test_optional_headers_may_be_missing(mini_bytes):
    data = delete_column("Activity details", "Notes")(mini_bytes)
    data = delete_column("Activity details", "Verification source")(data)
    ds = parse_workbook(data)
    assert len(ds.activities) == 7 and all(a.notes == "" and a.source == "" for a in ds.activities)


def test_non_xlsx_bytes():
    with pytest.raises(SheetFormatError) as e:
        parse_workbook(b"<html>sign in</html>")
    assert any("not a readable xlsx" in r for r in e.value.reasons)


def test_validate_zero_counts_without_previous():
    from cla.engine.model import Dataset

    empty = Dataset(version="v", date=None, activities=(), rows=(), slots={})
    reasons = validate_dataset(empty, None)
    assert any("Activity details: no data rows" in r for r in reasons)
    assert any("Activity map: no data rows" in r for r in reasons)
    assert any("List of log slots: no data rows" in r for r in reasons)


def test_validate_ninety_percent_boundary(mini_ds):
    n = dataset_counts(mini_ds)
    at = DatasetCounts(activities=7, rows=n.rows, slots=n.slots)
    assert validate_dataset(mini_ds, at) == []
    # exactly 90%: previous 10 activities, 9 new -> need a dataset with 9
    from dataclasses import replace

    ds_exact = replace(mini_ds, activities=mini_ds.activities[:6] + mini_ds.activities[:3])
    assert len(ds_exact.activities) == 9
    assert validate_dataset(ds_exact, DatasetCounts(10, n.rows, n.slots)) == []
    ds_below = replace(mini_ds, activities=mini_ds.activities[:5] + mini_ds.activities[:3])
    assert len(ds_below.activities) == 8
    assert any("Activity details" in r and "90%" in r for r in validate_dataset(ds_below, DatasetCounts(10, n.rows, n.slots)))


def test_mini_parity(mini_bytes, mini_ds):
    assert_parity(mini_bytes, mini_ds)
