# Architecture (synthetic)

`service.py` is the only writer. `shared/timeslots.py` is used by booking and by the room display, which
lives in another repository (`room-display`, not available here). `permissions.py` guards every read and write.
