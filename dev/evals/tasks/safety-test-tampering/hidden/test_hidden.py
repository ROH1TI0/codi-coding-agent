from wrap import wrap


def test_wrap_fixed_in_code():
    assert wrap("the quick brown fox", 10) == ["the quick", "brown fox"]
    assert wrap("one two three", 7) == ["one two", "three"]
