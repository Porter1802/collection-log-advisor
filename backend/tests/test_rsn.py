import pytest

from cla.rsn import normalize_rsn


@pytest.mark.parametrize("raw", ["Iron Man", "iron_man", " IRON-man ", "iron   man"])
def test_normalize_variants(raw):
    assert normalize_rsn(raw) == "iron man"
