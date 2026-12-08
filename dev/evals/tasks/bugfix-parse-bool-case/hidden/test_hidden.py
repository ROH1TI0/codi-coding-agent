import pytest
from env import parse_bool


def test_case_insensitive():
    assert parse_bool("False") is False
    assert parse_bool(" YES ") is True
    assert parse_bool("On") is True
    assert parse_bool("0") is False


def test_rejects_unknown():
    with pytest.raises(ValueError):
        parse_bool("maybe")
