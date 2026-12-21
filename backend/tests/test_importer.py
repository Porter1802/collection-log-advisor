import pytest

from conftest import assert_parity, drop_tab, rename_header, set_cell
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


def test_hash_stable(mini_bytes):
    assert content_hash(parse_workbook(mini_bytes)) == content_hash(parse_workbook(mini_bytes))
    changed = set_cell("Activity details", 2, "Completions/hr (main)", 51)(mini_bytes)
    assert content_hash(parse_workbook(changed)) != content_hash(parse_workbook(mini_bytes))


def test_mini_parity(mini_bytes, mini_ds):
    assert_parity(mini_bytes, mini_ds)
