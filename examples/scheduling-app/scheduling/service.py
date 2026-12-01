from scheduling.permissions import can_cancel, can_view
from scheduling.shared.timeslots import overlaps


class Service:
    def __init__(self, store):
        self.store = store

    def book(self, user, room, start, end, confirmed=False):
        if not confirmed:
            raise ValueError("confirmation required")
        if not start < end:
            raise ValueError("empty or reversed slot")
        items = self.store.load()
        if any(a["room"] == room and overlaps(start, end, a["start"], a["end"]) for a in items):
            raise ValueError("conflict")
        item = {"id": max([a["id"] for a in items], default=0) + 1, "client_id": user["id"],
                "room": room, "start": start, "end": end}
        self.store.save(items + [item])
        return item

    def view(self, user, appointment_id):
        item = next(a for a in self.store.load() if a["id"] == appointment_id)
        if not can_view(user, item):
            raise PermissionError("not your appointment")
        return item

    def cancel(self, user, appointment_id):
        items = self.store.load()
        item = next(a for a in items if a["id"] == appointment_id)
        if not can_cancel(user, item):
            raise PermissionError("not your appointment")
        self.store.save([a for a in items if a["id"] != appointment_id])
