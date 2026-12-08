from stats import mode


def test_mode():
    assert mode([1, 2, 2, 3]) == 2
    assert mode([3, 1, 3, 1]) == 1
    assert mode([7]) == 7
    assert mode([]) is None
    assert mode([2.5, 2.5, 1.0]) == 2.5
