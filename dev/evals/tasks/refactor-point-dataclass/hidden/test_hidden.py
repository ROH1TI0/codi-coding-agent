import dataclasses

import pytest
from geometry import Point


def test_dataclass():
    assert dataclasses.is_dataclass(Point)
    p = Point(3, 4)
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.x = 1
    assert {Point(1, 2), Point(1, 2)} == {Point(1, 2)}


def test_behaviour():
    assert Point(3, 4) == Point(3, 4) and Point(3, 4) != Point(4, 3)
    assert repr(Point(1, 2)) == "Point(x=1, y=2)"
    assert Point(0, 0).distance_to(Point(3, 4)) == 5
