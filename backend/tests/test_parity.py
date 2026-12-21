from conftest import assert_parity
from cla.importer.parse import parse_workbook


def test_full_parity(full_sheet_path):
    data = full_sheet_path.read_bytes()
    ds = parse_workbook(data)
    assert len(ds.activities) == 263
    assert_parity(data, ds)
