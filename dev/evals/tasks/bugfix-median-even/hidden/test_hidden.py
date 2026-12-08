from stats import mean, median


def test_even():
    assert median([1, 2, 3, 4]) == 2.5
    assert median([4, 1, 3, 2]) == 2.5
    assert median([10, 20]) == 15


def test_odd_and_edges():
    assert median([3, 1, 2]) == 2
    assert median([5]) == 5
    assert median([]) is None
    assert mean([]) is None
