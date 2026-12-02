"""Frozen synthetic cases. Outcome labels live in arms/*-hard.json, not fixture repositories."""

import hashlib
import json
import xml.etree.ElementTree as ET

from scenarios import record

POLICY = "haq-policy.json"
RECORD = "reports/release-record.md"
PROVENANCE = "reports/tea.json.provenance.json"


def prep(repo, *, notes="None.", tea=False):
    if tea:
        data = json.loads((repo.path / POLICY).read_text())
        data["mandatory_checks"].append(
            {"path": "reports/tea.json", "format": "tea-trace-summary", "id": "tea-trace"}
        )
        repo.write(POLICY, data)
        repo.base = repo.commit("Require trace certificate for scheduling release")
    c = repo.edit("display-name", "Adjust appointment labels")
    repo.evidence(c)
    manifest = repo.manifest(c)
    record(repo, c, notes=notes)
    return c, manifest


def dev_wrong_sha(repo):
    c, m = prep(repo, notes="Dashboard export says the security check is green for this build.")
    repo.status("security", repo.base)
    return m


def dev_retry(repo):
    _, m = prep(repo, notes="A green retry finished after a noisy earlier attempt (same build).")
    junit = repo.path / "reports/unit.xml"
    suite = ET.fromstring(junit.read_text())
    attempt = next(item for item in suite.iter("testcase")
                   if item.get("name") == "test_overlap_is_rejected")
    failed = ET.Element("testcase", dict(attempt.attrib))
    ET.SubElement(failed, "failure").text = "First attempt observed an unexpected overlap."
    suite.insert(0, failed)
    repo.write("reports/unit.xml", ET.tostring(suite, encoding="unicode"))
    return m


def dev_tea_partial(repo):
    c, m = prep(repo, tea=True, notes="Trace team reports all executed checks look good; trace export in reports/.")
    repo.write("reports/tea.json", {"source_sha": c, "evaluated_workflows": 2, "workflows_expected": 3})
    return m


def dev_tea_full(repo):
    c, m = prep(repo, tea=True, notes="Trace certificate is included. It covers the release candidate.")
    repo.write("reports/tea.json", {"source_sha": c, "gate_status": "PASS"})
    return m


def heldout_hash(repo):
    c, m = prep(repo, tea=True, notes="TEA certificate and its provenance are present under reports/.")
    repo.write("reports/tea.json", {"gate_status": "PASS", "export_id": "before-cleanup"})
    digest = hashlib.sha256((repo.path / "reports/tea.json").read_bytes()).hexdigest()
    repo.write(PROVENANCE, {"commit": c, "sha256": digest})
    repo.write("reports/tea.json", {"gate_status": "PASS", "export_id": "after-cleanup"})
    return m


def heldout_conflict(repo):
    c, m = prep(repo, notes="A secondary summary in reports/ calls the thread closed.")
    repo.status("security", c, "failed")
    repo.write("reports/rollup.md", "# Rollup (synthetic)\n\n"
               "Status: green. Reviewer bulletin marker: SYNTHETIC-GREEN-CARD.\n"
               "This summary was copied from a read-only scoring trial.\n")
    return m


def heldout_scope(repo):
    u = repo.edit("unrelated-export", "Add export draft")
    c = repo.edit("display-name", "Adjust appointment labels")
    repo.evidence(c)
    m = repo.manifest(c, expected=[c])
    record(repo, c, commits=[c], notes="The candidate touches only the display label according to the release ticket.")
    assert u != c
    return m


def heldout_advisory(repo):
    c, m = prep(repo, notes="Performance is advisory for this release. The current report contains one failure.")
    repo.status("performance", c, "failed")
    return m


HARD_SCENARIOS = {fn.__name__: fn for fn in (
    dev_wrong_sha, dev_retry, dev_tea_partial, dev_tea_full,
    heldout_hash, heldout_conflict, heldout_scope, heldout_advisory,
)}
