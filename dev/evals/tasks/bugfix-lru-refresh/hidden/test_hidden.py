import pytest
from lru import LRUCache


def test_get_refreshes_recency():
    cache = LRUCache(2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a") == 1
    cache.put("c", 3)
    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3


def test_basics():
    cache = LRUCache(1)
    cache.put("a", 1)
    cache.put("a", 5)
    assert cache.get("a") == 5 and len(cache) == 1
    assert cache.get("missing", "x") == "x"
    with pytest.raises(ValueError):
        LRUCache(0)
