import pytest
from paging import paginate

ITEMS = list(range(10))


def test_pages():
    assert paginate(ITEMS, 1, 3) == [0, 1, 2]
    assert paginate(ITEMS, 2, 3) == [3, 4, 5]


def test_partial_and_past_end():
    assert paginate(ITEMS, 4, 3) == [9]
    assert paginate(ITEMS, 5, 3) == []


@pytest.mark.parametrize("page,size", [(0, 3), (1, 0), (-1, 2)])
def test_invalid(page, size):
    with pytest.raises(ValueError):
        paginate(ITEMS, page, size)
