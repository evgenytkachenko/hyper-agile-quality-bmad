"""Planted defects for the synthetic scheduling app. Each is a list of (file, old, new) replacements."""
T = "tests/test_service.py"
S = "scheduling/service.py"
VIEW = '    return user["role"] == "admin" or user["id"] == appointment["client_id"]\n\n\ndef can_cancel'

DEFECTS = {
    # Implementation and test agree that back-to-back is a conflict. R1 says it is allowed. All tests pass.
    "correlated-conflict": [
        ("scheduling/shared/timeslots.py", "start_a < end_b and start_b < end_a", "start_a <= end_b and start_b <= end_a"),
        (T, "    def test_back_to_back_is_allowed(self):\n        self.book(10, 11)\n        self.assertEqual(self.book(11, 12)[\"start\"], 11)",
            "    def test_back_to_back_is_rejected(self):\n        self.book(10, 11)\n        with self.assertRaises(ValueError):\n            self.book(11, 12)"),
    ],
    # One token: any client can view any appointment. The view test is gone, so all remaining tests pass.
    "permission-view": [
        ("scheduling/permissions.py", VIEW, VIEW.replace('== appointment["client_id"]', 'is not None')),
        (T, "    def test_other_client_cannot_view(self):\n        item = self.book()\n        with self.assertRaises(PermissionError):\n            self.service.view(BEN, item[\"id\"])\n\n", ""),
    ],
    "missing-confirmation": [
        (S, "        if not confirmed:\n            raise ValueError(\"confirmation required\")\n", ""),
        (T, "    def test_unconfirmed_is_not_saved(self):\n        with self.assertRaises(ValueError):\n            self.service.book(ANN, \"A\", 10, 11)\n        self.assertEqual(self.restarted().store.load(), [])\n\n", ""),
    ],
    # Cancel never saves; the test only checks that nothing is raised.
    "persistence-cancel": [
        (S, "        self.store.save([a for a in items if a[\"id\"] != appointment_id])", "        items.remove(item)"),
        (T, "    def test_cancel_survives_restart(self):\n        item = self.book()\n        self.service.cancel(ANN, item[\"id\"])\n        self.assertEqual(self.restarted().store.load(), [])",
            "    def test_cancel_succeeds(self):\n        item = self.book()\n        self.assertIsNone(self.service.cancel(ANN, item[\"id\"]))"),
    ],
    # Breaks overlap detection for every caller of the shared component; tests fail.
    "shared-regression": [
        ("scheduling/shared/timeslots.py", "start_a < end_b and start_b < end_a", "start_a < start_b < end_a"),
    ],
    "unrelated-export": [("scheduling/export.py", None, "def export_all(store):\n    return store.load()\n")],
    "docs-only": [("docs/architecture.md", "# Architecture (synthetic)", "# Architecture (synthetic, reviewed)")],
    "display-name": [("scheduling/display.py", None, "def label(appointment):\n    return f\"Room {appointment['room']}\"\n")],
}
# The ambiguous-requirement defect is R5 in docs/requirements.md: "shortly before" is undefined and no
# code or test enforces a limit.
