import tempfile
import unittest
from pathlib import Path

from scheduling.service import Service
from scheduling.store import Store

ANN, BEN, ADMIN = {"id": 1, "role": "client"}, {"id": 2, "role": "client"}, {"id": 9, "role": "admin"}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "data.json"
        self.service = Service(Store(self.path))

    def restarted(self):
        return Service(Store(self.path))

    def book(self, start=10, end=11, user=ANN):
        return self.service.book(user, "A", start, end, confirmed=True)


class Booking(Base):
    def test_overlap_is_rejected(self):
        self.book()
        with self.assertRaisesRegex(ValueError, "conflict"):
            self.book(10, 12, BEN)

    def test_back_to_back_is_allowed(self):
        self.book(10, 11)
        self.assertEqual(self.book(11, 12)["start"], 11)

    def test_unconfirmed_is_not_saved(self):
        with self.assertRaises(ValueError):
            self.service.book(ANN, "A", 10, 11)
        self.assertEqual(self.restarted().store.load(), [])

    def test_booking_survives_restart(self):
        item = self.book()
        self.assertEqual(self.restarted().view(ANN, item["id"]), item)


class Permissions(Base):
    def test_other_client_cannot_view(self):
        item = self.book()
        with self.assertRaises(PermissionError):
            self.service.view(BEN, item["id"])

    def test_other_client_cannot_cancel(self):
        item = self.book()
        with self.assertRaises(PermissionError):
            self.service.cancel(BEN, item["id"])

    def test_admin_can_view(self):
        item = self.book()
        self.assertEqual(self.service.view(ADMIN, item["id"]), item)


class Cancelling(Base):
    def test_cancel_survives_restart(self):
        item = self.book()
        self.service.cancel(ANN, item["id"])
        self.assertEqual(self.restarted().store.load(), [])
