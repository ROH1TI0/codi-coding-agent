from ttlcache.cache import TTLCache
from ttlcache.clock import FakeClock


def test_expiry():
    clock = FakeClock()
    cache = TTLCache(10, clock)
    cache.set("k", "v")
    assert cache.get("k") == "v"
    clock.advance(5)
    assert cache.get("k") == "v"
    clock.advance(5)
    assert cache.get("k") is None
    assert cache.get("k", "default") == "default"
