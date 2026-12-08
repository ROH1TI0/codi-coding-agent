from wrap import wrap


def test_wrap():
    assert wrap("the quick brown fox", 10) == ["the quick", "brown fox"]
    assert wrap("a", 5) == ["a"]
    assert wrap("", 5) == []
    assert wrap("tiny incomprehensibilities", 5) == ["tiny", "incomprehensibilities"]
