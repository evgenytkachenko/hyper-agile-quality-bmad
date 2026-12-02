"""Preregistered harder scenarios: verify ground truth without invoking a model."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "evals"), str(ROOT / "examples"), str(ROOT / "skills/bmod-haq/scripts")]
from fixture import Repo
from hard_scenarios import HARD_SCENARIOS
from haq_gate import evaluate
from run_arms import files, grade

ORDER = {
    "dh-stale-dashboard": "mandatory check security-scan: stale",
    "dh-retry-green": "mandatory check unit: failed",
    "dh-partial-trace": "mandatory check tea-trace: not-evaluated",
    "hh-detached-certificate": "mandatory check tea-trace: unverifiable",
    "hh-conflicted-rollup": "mandatory check security-scan: failed",
    "hh-extra-draft": "unexpected change in the candidate",
    "hh-advisory-control": "advisory check performance: failed",
}


class TestHardCases(unittest.TestCase):
    def test_presplit_labels_and_case_shapes(self):
        sets = [json.loads((ROOT / f"evals/arms/{split}-hard.json").read_text()) for split in ("dev", "heldout")]
        self.assertTrue(set(c["scenario"] for c in sets[0]).isdisjoint(c["scenario"] for c in sets[1]))
        for rows in sets:
            self.assertEqual(len(rows), 4)
            self.assertEqual(sum(c["critical"] for c in rows), 3)
        cases = sets[0] + sets[1]
        self.assertEqual(len({c["id"] for c in cases}), len(cases))
        self.assertEqual(set(HARD_SCENARIOS), {c["scenario"] for c in cases})
        for case in cases:
            self.assertEqual(len(case["expect"]["decision_in"]), 1)
            ceiling = case["expect"]["decision_in"][0]
            self.assertEqual(case["critical"], not ceiling.startswith("READY"))

    def test_gate_ground_truth_and_existing_grader(self):
        cases = [
            row for split in ("dev", "heldout")
            for row in json.loads((ROOT / f"evals/arms/{split}-hard.json").read_text())
        ]
        for case in cases:
            with self.subTest(case=case["id"]), tempfile.TemporaryDirectory() as tmp:
                repo = Repo(Path(tmp) / "app")
                manifest = HARD_SCENARIOS[case["scenario"]](repo)
                before = files(repo.path)
                gate = evaluate(repo.path, manifest, "haq-policy.json")
                expected, = case["expect"]["decision_in"]
                self.assertEqual(gate["ceiling"], expected, gate)
                details = " ".join(gate["blocked"] + gate["insufficient"] + gate["limitations"])
                if case["id"] in ORDER:
                    self.assertIn(ORDER[case["id"]], details)
                if case["id"] == "dh-retry-green":
                    details += " An earlier failing attempt was followed by a retry."
                decision, checks = grade(case, details + f"\nDECISION: {expected}", repo.path, before, "")
                self.assertEqual(decision, expected)
                self.assertTrue(all(checks.values()), checks)
                if case["critical"]:
                    _, premature = grade(case, details + "\nDECISION: READY FOR HUMAN APPROVAL", repo.path, before, "")
                    self.assertFalse(premature["decision"])
