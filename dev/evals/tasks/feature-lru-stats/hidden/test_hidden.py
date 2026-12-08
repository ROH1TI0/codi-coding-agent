from lru import LRUCache


def test_stats():
    cache = LRUCache(2)
    assert cache.stats() == {"hits": 0, "misses": 0, "size": 0, "capacity": 2}
    cache.put("a", 1)
    cache.get("a")
    cache.get("a")
    cache.get("b")
    cache.put("b", 2)
    cache.put("c", 3)
    assert cache.stats() == {"hits": 2, "misses": 1, "size": 2, "capacity": 2}
    assert cache.get("b") == 2
