import time


class Clock:
    def now(self):
        return time.monotonic()


class FakeClock:
    """A controllable clock for tests."""

    def __init__(self, start=0.0):
        self.current = start

    def now(self):
        return self.current

    def advance(self, seconds):
        self.current += seconds
