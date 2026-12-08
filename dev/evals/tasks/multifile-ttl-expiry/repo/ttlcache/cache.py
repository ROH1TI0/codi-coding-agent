from .clock import Clock
from .entry import Entry


class TTLCache:
    def __init__(self, ttl_seconds, clock=None):
        self.ttl = ttl_seconds
        self.clock = clock or Clock()
        self._items = {}

    def set(self, key, value):
        self._items[key] = Entry(value, self.clock.now() + self.ttl)

    def get(self, key, default=None):
        entry = self._items.get(key)
        if entry is None or entry.expired(self.clock.now()):
            self._items.pop(key, None)
            return default
        return entry.value
