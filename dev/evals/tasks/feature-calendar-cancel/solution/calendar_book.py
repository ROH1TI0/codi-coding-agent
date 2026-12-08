from itertools import count

from schedule import overlaps


class Calendar:
    def __init__(self):
        self.appointments = {}
        self._ids = count(1)

    def book(self, who, start, end):
        """Book [start, end) for who and return the appointment id."""
        for other in self.appointments.values():
            if overlaps(start, end, other["start"], other["end"]):
                raise ValueError("slot already taken")
        appointment_id = next(self._ids)
        self.appointments[appointment_id] = {"who": who, "start": start, "end": end}
        return appointment_id

    def cancel(self, appointment_id):
        del self.appointments[appointment_id]
