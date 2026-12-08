from dataclasses import dataclass


@dataclass
class Entry:
    value: object
    expires_at: float

    def expired(self, now):
        return now >= self.expires_at
