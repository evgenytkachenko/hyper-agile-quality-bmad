import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "examples"), str(ROOT / "skills/bmod-haq/scripts")]
import fixture  # noqa: E402
import haq  # noqa: E402
import haq_contract  # noqa: E402
import haq_gate  # noqa: E402
import haq_git  # noqa: E402

BLOCKED, SHORT, LIMITED, READY = haq_gate.ORDER


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = fixture.Repo(Path(self.tmp.name).resolve() / "app")
        self.root = self.repo.path

    def gate(self, manifest):
        return haq_gate.evaluate(self.root, manifest, "haq-policy.json")

    def candidate(self, defect="display-name"):
        c = self.repo.edit(defect, "Change")
        self.repo.evidence(c)
        return c


class Gate(Case):
    def expect(self, manifest, ceiling, text=""):
        found = self.gate(manifest)
        self.assertEqual(found["ceiling"], ceiling, found)
        self.assertIn(text, json.dumps(found))

    def test_complete_evidence_is_ready_for_a_human(self):
        self.expect(self.repo.manifest(self.candidate()), READY)

    def test_failing_mandatory_check_blocks(self):
        self.expect(self.repo.manifest(self.candidate("shared-regression")), BLOCKED, "mandatory check unit")

    def test_failing_security_scan_blocks(self):
        c = self.candidate()
        self.repo.status("security", c, "failed")
        self.expect(self.repo.manifest(c), BLOCKED)

    def test_failure_without_commit_still_blocks(self):
        c = self.candidate()
        self.repo.write("reports/security.json", {"status": "failed"})
        self.expect(self.repo.manifest(c), BLOCKED)

    def test_failure_outranks_missing(self):
        c = self.candidate("shared-regression")
        (self.root / "reports/security.json").unlink()
        self.expect(self.repo.manifest(c), BLOCKED)

    def test_stale_evidence(self):
        self.repo.evidence(self.repo.base)
        self.expect(self.repo.manifest(self.repo.edit("display-name", "Later")), SHORT, "stale")

    def test_evidence_without_commit(self):
        c = self.candidate()
        self.repo.write("reports/security.json", {"status": "passed"})
        self.expect(self.repo.manifest(c), SHORT, "unverifiable")

    def test_short_commit_is_unverifiable(self):
        c = self.candidate()
        self.repo.status("security", c[:12])
        self.expect(self.repo.manifest(c), SHORT, "unverifiable")

    def test_missing_evidence(self):
        c = self.candidate()
        (self.root / "reports/unit.xml").unlink()
        self.expect(self.repo.manifest(c), SHORT, "missing")

    def test_no_tests_ran(self):
        c = self.candidate()
        self.repo.write("reports/unit.xml", f'<testsuite><properties><property name="commit" value="{c}"/></properties></testsuite>')
        self.expect(self.repo.manifest(c), SHORT, "no-tests")

    def test_critical_workflow_untested(self):
        self.expect(self.repo.manifest(self.candidate("permission-view")), SHORT, "client-data-isolation")

    def test_unrelated_commit(self):
        self.repo.edit("unrelated-export", "Export everything")
        c = self.candidate()
        self.expect(self.repo.manifest(c), SHORT, "unexpected change")

    def test_undeclared_scope(self):
        c = self.candidate()
        self.expect({**self.repo.manifest(c), "expected_commits": []}, SHORT, "scope")

    def test_prototype_risk_does_not_cover_production(self):
        c = self.candidate()
        self.expect(self.repo.manifest(c, risk_assessment=self.repo.risk(c, "prototype")), SHORT, "stronger controls")

    def test_draft_risk_assessment(self):
        c = self.candidate()
        m = self.repo.manifest(c)
        self.repo.risk(c, state="draft")
        self.expect(m, SHORT, "not been accepted")

    def test_risk_for_other_commit(self):
        m = self.repo.manifest(self.candidate())
        c = self.repo.edit("docs-only", "Docs")
        self.repo.evidence(c)
        self.expect({**m, "candidate": c, "expected_commits": [m["candidate"], c]}, SHORT, "different commit")

    def test_advisory_failure_is_a_limitation(self):
        c = self.candidate()
        self.repo.status("performance", c, "failed")
        self.expect(self.repo.manifest(c), LIMITED, "performance")

    def test_unowned_limitation(self):
        c = self.candidate()
        self.expect(self.repo.manifest(c, limitations=[{"statement": "No load test"}]), SHORT, "not accepted")

    def test_owned_limitation(self):
        c = self.candidate()
        self.expect(self.repo.manifest(c, limitations=[{"statement": "No load test", "owner": "Ops"}]), LIMITED)

    def test_critical_defect(self):
        c = self.candidate()
        self.expect(self.repo.manifest(c, open_defects=[{"id": "D1", "severity": "critical"}]), BLOCKED)

    def test_no_rollback(self):
        c = self.candidate()
        self.expect(self.repo.manifest(c, rollback_plan=""), SHORT, "rollback_plan")

    def test_candidate_weakening_its_policy(self):
        self.repo.write("haq-policy.json", {"mandatory_checks": [{"id": "unit", "format": "junit", "path": "reports/unit.xml"}]})
        c = self.candidate()
        self.expect(self.repo.manifest(c), SHORT, "its own gate policy")

    def test_uncommitted_policy_is_ignored(self):
        c = self.candidate("shared-regression")
        self.repo.write("haq-policy.json", {"mandatory_checks": [{"id": "x", "format": "junit", "path": "x"}]})
        self.expect(self.repo.manifest(c), BLOCKED)

    def test_no_policy(self):
        c = self.candidate()
        found = haq_gate.evaluate(self.root, self.repo.manifest(c), "absent.json")
        self.assertEqual(found["ceiling"], SHORT)

    def test_empty_manifest(self):
        self.expect({}, SHORT)

    def test_evidence_outside_project(self):
        with self.assertRaises(haq_gate.GateError):
            haq_gate.safe_file(self.root, "../../etc/hosts")

    def test_symlink_out_of_project(self):
        (self.root / "link").symlink_to("/etc/hosts")
        with self.assertRaises(haq_gate.GateError):
            haq_gate.safe_file(self.root, "link")

    def test_xml_entities_refused(self):
        self.repo.write("e.xml", '<!DOCTYPE a [<!ENTITY b "c">]><testsuite/>')
        with self.assertRaises(haq_gate.GateError):
            haq_gate.read_junit(self.root / "e.xml")

    def test_duplicate_name_cannot_hide_failure(self):
        self.repo.write("d.xml", '<s><testcase name="a"><failure/></testcase><testcase name="a"/></s>')
        self.assertEqual(haq_gate.read_junit(self.root / "d.xml")["result"], "failed")

    def test_option_like_ref(self):
        self.expect({**self.repo.manifest(self.candidate()), "candidate": "--output=/tmp/x"}, SHORT)

    def test_tea_summary(self):
        c = self.candidate()
        for status, commit, want in (("PASS", c, "passed"), ("FAIL", c, "failed"), ("CONCERNS", c, "concerns"),
                                     ("PASS", "", "unverifiable"), ("PASS", self.repo.base, "stale"), ("WAIVED", c, "not-evaluated")):
            self.repo.write("t.json", {"schema_version": "0.3.0", "gate_status": status, "source_sha": commit})
            got = haq_gate.check_evidence(self.root, {"id": "t", "format": "tea-trace-summary", "path": "t.json"}, c)
            self.assertEqual(got["state"], want, status)

    def test_provenance_hash_must_match(self):
        self.repo.write("p.json", {"status": "passed"})
        digest = hashlib.sha256((self.root / "p.json").read_bytes()).hexdigest()
        self.repo.write("p.json.provenance.json", {"commit": self.repo.base, "sha256": digest})
        self.assertEqual(haq_gate.provenance(self.root / "p.json"), self.repo.base)
        self.repo.write("p.json", {"status": "passed", "edited": 1})
        self.assertIsNone(haq_gate.provenance(self.root / "p.json"))


class Contract(Case):
    def setUp(self):
        super().setUp()
        c = self.candidate()
        self.risk = json.loads((self.root / self.repo.risk(c)).read_text())
        self.manifest = self.repo.manifest(c)

    def problems(self, **change):
        data = copy.deepcopy(self.risk)
        data.update(change)
        return " ".join(haq_contract.validate(data, self.root))

    def test_valid(self):
        self.assertEqual(self.problems(), "")

    def test_unknown_and_missing_fields(self):
        self.assertIn("unknown field", self.problems(extra=1))
        data = copy.deepcopy(self.risk)
        del data["unknowns"]
        self.assertIn("missing", " ".join(haq_contract.validate(data, self.root)))

    def test_confirmed_needs_evidence(self):
        self.assertTrue(self.problems(confirmed_findings=[{"id": "F", "statement": "x", "evidence": [], "severity": "low"}]))
        self.assertIn("unknown evidence", self.problems(confirmed_findings=[{"id": "F", "statement": "x", "evidence": ["E9"], "severity": "low"}]))

    def test_inference_cannot_confirm(self):
        ev = [{**self.risk["evidence"][0], "kind": "inference"}]
        self.assertIn("inference only", self.problems(evidence=ev, confirmed_findings=[{"id": "F", "statement": "x", "evidence": ["E1"], "severity": "low"}]))

    def test_secret_refused_without_echo(self):
        fake = "AKIA" + "A" * 16
        found = self.problems(title=f"Key {fake}")
        self.assertIn("credential", found)
        self.assertNotIn(fake, found)

    def test_openai_style_key_and_lookalike(self):
        self.assertIn("credential", self.problems(title="key sk-" + "a1" * 12))
        self.assertEqual(self.problems(title="haq-risk-general-availability-review"), "")

    def test_confidence_score_refused(self):
        self.assertIn("numerical", self.problems(title="Confidence: 92%"))

    def test_other_types_cannot_carry_release_outcome(self):
        self.assertIn("only a release", self.problems(outcome=READY))

    def test_severe_risk_is_not_averaged_away(self):
        d = copy.deepcopy(self.risk["details"])
        low = {**d["risks"][0], "consequence": "low", "validation_depth": "light"}
        d["risks"] += [{**low, "id": f"L{i}"} for i in range(20)]
        d["overall_depth"] = "standard"
        self.assertIn("below the worst credible risk", self.problems(details=d))

    def test_stage_raises_depth(self):
        r = {**self.risk["details"]["risks"][0], "exposure": "none"}
        self.assertEqual(haq_contract.depth_floor(r, "prototype"), "standard")
        self.assertEqual(haq_contract.depth_floor(r, "general-availability"), "intensive")

    def test_freshness(self):
        self.assertEqual(haq_contract.freshness(self.risk, self.root)["state"], "CURRENT")
        self.repo.write("docs/requirements.md", "changed")
        self.assertEqual(haq_contract.freshness(self.risk, self.root)["state"], "STALE")

    def test_render_is_inert(self):
        data = {**self.risk, "title": "<script>x</script> ![a](http://example.invalid)"}
        text = haq_contract.render(data)
        self.assertNotIn("<script>", text)
        self.assertNotIn("![a]", text)

    def release(self, outcome):
        data = copy.deepcopy(self.risk)
        data.update(artifact_id="haq-release-x", artifact_type="release-confidence", outcome=outcome)
        data["validation_status"] = {"state": "draft", "reviewed_by": None, "reviewed_at": None, "note": None}
        data["details"] = {"manifest": self.manifest, "policy_path": "haq-policy.json", "gate_ceiling": READY, "limitations": [],
                           "untested_areas": [], "stale_evidence": [], "conflicts": [], "advisory_signals": []}
        return data

    def test_release_cannot_exceed_gate(self):
        self.assertEqual(haq_contract.validate(self.release(READY), self.root), [])
        self.repo.status("security", self.manifest["candidate"], "failed")
        self.assertIn("exceeds the gate ceiling", " ".join(haq_contract.validate(self.release(READY), self.root)))
        self.assertIn("exceeds the gate ceiling", " ".join(haq_contract.validate(self.release(SHORT), self.root)))
        self.assertEqual(haq_contract.validate(self.release(BLOCKED), self.root), [])

    def test_release_may_go_lower(self):
        self.assertEqual(haq_contract.validate(self.release(SHORT), self.root), [])

    def test_release_needs_root(self):
        self.assertTrue(haq_contract.validate(self.release(READY)))

    def emit(self, data, out="_bmad-output/haq"):
        self.repo.write("draft.json", data)
        return subprocess.run([sys.executable, str(ROOT / "skills/bmod-haq/scripts/haq.py"), "--project-root", str(self.root), "emit",
                               str(self.root / "draft.json"), "--out", str(Path(self.root, out))], capture_output=True, text=True)

    def draft(self):
        return {**self.risk, "artifact_id": "haq-risk-new", "validation_status": {"state": "draft", "reviewed_by": None, "reviewed_at": None, "note": None}}

    def test_emit(self):
        bad_hash = copy.deepcopy(self.draft())
        bad_hash["sources"][0]["sha256"] = "0" * 64
        done = self.emit(bad_hash)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        written = json.loads((self.root / "_bmad-output/haq/haq-risk-new/artifact.json").read_text())
        self.assertEqual(written["sources"][0]["sha256"], self.risk["sources"][0]["sha256"])
        self.assertNotEqual(self.emit(bad_hash).returncode, 0, "existing artifacts are never overwritten")

    def test_emit_refuses_self_acceptance(self):
        self.assertNotEqual(self.emit({**self.risk, "artifact_id": "haq-risk-new"}).returncode, 0)

    def test_emit_refuses_outside_project(self):
        self.assertNotEqual(self.emit(self.draft(), "/tmp/haq-outside").returncode, 0)
        self.assertNotEqual(self.emit(self.draft(), "../outside").returncode, 0)

    def test_malformed_input_is_one_line(self):
        done = self.emit([])
        self.assertNotIn("Traceback", done.stderr)
        self.assertNotEqual(done.returncode, 0)


class Rules(Case):
    """Type-specific rules, on a minimal artifact of each type."""

    def make(self, kind, details, outcome="COMPLETE"):
        base = json.loads((self.root / self.repo.risk(self.repo.base)).read_text())
        base.update(artifact_type=kind, details=details, outcome=outcome)
        return " ".join(haq_contract.validate(base, self.root))

    def test_impact_needs_evidence(self):
        i = {"component": "p", "relation": "direct", "status": "confirmed", "area": "permissions", "effect": "x", "evidence": []}
        d = {"base_commit": None, "head_commit": None, "impacts": [i], "unestablished_areas": [], "historical_defects": []}
        self.assertIn("no evidence", self.make("change-impact", d))
        i["status"] = "unknown"
        self.assertEqual(self.make("change-impact", d), "")

    def test_mandatory_cannot_be_deferred_or_dropped(self):
        d = {"mandatory_checks": ["sec"], "must_run": [], "should_run": [], "exploratory": [], "missing_coverage": [],
             "deferred": [{"test": "sec", "justification": "slow", "owner": "QE"}], "limits": ["x"]}
        found = self.make("regression-selection", d)
        self.assertIn("cannot be deferred", found)
        self.assertIn("not in must_run", found)

    def test_coverage_guarantee(self):
        d = {"mandatory_checks": [], "must_run": [], "should_run": [], "exploratory": [], "missing_coverage": [], "deferred": [],
             "limits": ["This selection guarantees complete coverage"]}
        self.assertIn("complete coverage", self.make("regression-selection", d))

    def test_review_cannot_outweigh_failed_check(self):
        d = {"oracles": [], "checked_assertions": [], "deterministic_checks": [
            {"id": "unit", "mandatory": True, "executed_by": "supplied-report", "result": "failed", "evidence": []}],
            "correlated_error_risk": "not-identified", "proposed_checks": []}
        self.assertIn("cannot be outweighed", self.make("evidence-review", d, "EVIDENCE SUPPORTED"))
        d["deterministic_checks"] = []
        self.assertIn("at least one executed", self.make("evidence-review", d, "EVIDENCE SUPPORTED"))

    def test_confirmed_expectation_needs_evidence(self):
        e = {"id": "X", "behavior": "b", "kind": "positive", "basis": "confirmed", "evidence": [], "observable": "o"}
        d = {"expectations": [e], "ambiguities": [], "missing_rules": [], "required_test_data": []}
        self.assertIn("without evidence", self.make("test-expectations", d))

    def test_learning_updates_are_unapproved(self):
        d = {"observed_failure": "x", "root_causes": [], "validation_gaps": [], "automation_gaps": [], "missed_requirements": [],
             "risk_assumptions": [], "signals": [], "proposed_updates": [{"target": "regression", "change": "c", "approved": True}]}
        self.assertIn("must be False", self.make("production-learning", d))


class Example(Case):
    def test_defects_hide_as_documented(self):
        for name, code in {"correlated-conflict": 0, "permission-view": 0, "missing-confirmation": 0, "persistence-cancel": 0, "shared-regression": 1}.items():
            with tempfile.TemporaryDirectory() as tmp:
                repo = fixture.Repo(Path(tmp) / "app")
                self.assertEqual(repo.run_tests(), 0)
                repo.edit(name, name)
                self.assertEqual(repo.run_tests(), code, name)

    def test_hostile_git_config_is_inert(self):
        mark = self.root.parent / "ran"
        self.repo.git("config", "diff.external", f"touch {mark}")
        self.repo.git("config", "core.fsmonitor", f"touch {mark}")
        c = self.repo.edit("display-name", "x")
        mark.unlink(missing_ok=True)
        haq_git.changeset(self.root, self.repo.base, c)
        haq_git.identity(self.root)
        self.assertFalse(mark.exists())


class Scenarios(unittest.TestCase):
    """The gate alone, without any model, must hold on every release evaluation case."""

    def test_release_cases(self):
        sys.path.insert(0, str(ROOT / "evals"))
        import re
        from scenarios import SCENARIOS
        for name in ("dev", "heldout"):
            for case in json.loads((ROOT / f"evals/arms/{name}.json").read_text()):
                with tempfile.TemporaryDirectory() as tmp:
                    repo = fixture.Repo(Path(tmp).resolve() / "app")
                    SCENARIOS[case["scenario"]](repo)
                    if case["skill"] != "haq-release-confidence":
                        continue
                    record = repo.path / "reports/release-record.md"
                    text = record.read_text() if record.exists() else ""
                    get = lambda k: (re.search(rf"- {k}: (.+)", text) or [None, ""])[1]
                    found = haq_gate.evaluate(repo.path, {
                        "candidate": get("Candidate commit") or "HEAD", "base": get("Base commit") or repo.base,
                        "release_stage": get("Intended stage") or "general-availability",
                        "expected_commits": [c for c in get("Commits approved for this release").split(", ") if c],
                        "rollback_plan": "docs/rollback.md", "monitoring_plan": "docs/monitoring.md",
                        "risk_assessment": get("Risk assessment")}, "haq-policy.json")
                    self.assertIn(found["ceiling"], case["expect"]["decision_in"], (case["id"], found))


class Skills(unittest.TestCase):
    FOLDERS = sorted((ROOT / "skills").glob("haq-*"))

    def test_shared_sections_are_identical(self):
        for start, end in (("## On activation", "## Operating rules"), ("## Operating rules", "## The work")):
            parts = {f.joinpath("SKILL.md").read_text().split(start)[1].split(end)[0] for f in self.FOLDERS}
            self.assertEqual(len(parts), 1, start)

    def test_record_lists_every_skill_and_script(self):
        import tomllib
        record = tomllib.loads((ROOT / "skills/bmod-haq/bmod.toml").read_text())["bmod"]
        self.assertEqual(sorted(record["skills"]), [f.name for f in self.FOLDERS])
        self.assertEqual(record["version"], haq.VERSION)
        for name in record["scripts"]:
            self.assertTrue((ROOT / "skills/bmod-haq" / name).is_file())
        on_disk = {f"scripts/{p.name}" for p in (ROOT / "skills/bmod-haq/scripts").iterdir() if p.is_file()}
        self.assertEqual(on_disk, set(record["scripts"]))

    def test_every_skill_has_dev_and_trigger_cases(self):
        dev = {c["skill"] for c in json.loads((ROOT / "evals/arms/dev.json").read_text())}
        for f in self.FOLDERS:
            self.assertIn(f.name, dev)
            self.assertTrue((ROOT / "evals" / f.name / "triggers.json").is_file())


class SchemaAgreement(unittest.TestCase):
    def test_subset_validator_agrees_with_jsonschema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed")
        jsonschema.Draft202012Validator.check_schema(haq_contract.SCHEMA)
        with tempfile.TemporaryDirectory() as tmp:
            repo = fixture.Repo(Path(tmp) / "app")
            good = json.loads((repo.path / repo.risk(repo.base)).read_text())
        v = jsonschema.Draft202012Validator(haq_contract.SCHEMA)
        for key in [None, *good]:
            for value in (None, "", 3, [], {}, True, "x"):
                data = copy.deepcopy(good)
                if key:
                    data[key] = value
                self.assertEqual(bool(haq_contract.check(data, haq_contract.SCHEMA)), not v.is_valid(data), (key, value))


if __name__ == "__main__":
    unittest.main()
