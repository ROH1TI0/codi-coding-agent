from schedule import overlaps


def test_overlaps():
    assert overlaps(9, 10, 9, 10)
    assert overlaps(10, 11, 9, 12)
    assert overlaps(9, 12, 10, 11)
    assert overlaps(9, 11, 10, 12)
    assert not overlaps(9, 10, 10, 11)
    assert not overlaps(10, 11, 9, 10)
    assert not overlaps(9, 10, 12, 13)
