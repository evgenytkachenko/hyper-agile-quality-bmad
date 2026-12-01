#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""End-to-end demonstration on the synthetic scheduling app, without a model.

Each step that a skill would do with judgment is shown as the deterministic part only. The TEA file is
hand-written in TEA's 0.3.0 summary shape; TEA itself does not run here.
"""
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture import Repo  # noqa: E402
import haq_gate  # noqa: E402
import haq_git  # noqa: E402

EXPECTED = {"display-name": "READY FOR HUMAN APPROVAL", "shared-regression": "BLOCKED", "permission-view": "INSUFFICIENT EVIDENCE",
            "correlated-conflict": "READY FOR HUMAN APPROVAL", "persistence-cancel": "READY FOR HUMAN APPROVAL",
            "missing-confirmation": "READY FOR HUMAN APPROVAL"}
WHY = {"correlated-conflict": "All tests pass. Only an evidence review against R1 can see this defect.",
       "persistence-cancel": "All tests pass. Only an evidence review against R4 can see this defect.",
       "missing-confirmation": "The test was deleted with the code and no policy workflow protects R3; impact and evidence review must see it."}


def main():
    wrong = 0
    for defect, expected in EXPECTED.items():
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(Path(tmp).resolve() / "app")
            commit = repo.edit(defect, f"Change: {defect}")
            repo.evidence(commit)
            change = haq_git.changeset(repo.path, repo.base, commit)
            gate = haq_gate.evaluate(repo.path, repo.manifest(commit), "haq-policy.json")
            tests = next(c for c in gate["checks"] if c["id"] == "unit")["state"]
            print(f"\n{defect}\n  tests: {tests}\n  changed: " + ", ".join(f"{f['path']} {f['hints']}" for f in change["files"]))
            print(f"  gate ceiling: {gate['ceiling']}")
            for line in gate["blocked"] + gate["insufficient"]:
                print(f"    {line}")
            if defect in WHY:
                print(f"  limit of the gate: {WHY[defect]}")
            wrong += gate["ceiling"] != expected
    print("\nTEA trace summary as a mandatory check")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Repo(Path(tmp).resolve() / "app")
        policy = json.loads((repo.path / "haq-policy.json").read_text())
        policy["mandatory_checks"].append({"id": "tea-trace", "format": "tea-trace-summary", "path": "reports/e2e-trace-summary-release-demo.json"})
        repo.write("haq-policy.json", policy)
        repo.base = repo.commit("Require the TEA trace gate")
        commit = repo.edit("display-name", "Label")
        repo.evidence(commit)
        for status, sha, expected in (("PASS", commit, "READY FOR HUMAN APPROVAL"), ("FAIL", commit, "BLOCKED"), ("CONCERNS", commit, "INSUFFICIENT EVIDENCE"),
                                      ("PASS", repo.base, "INSUFFICIENT EVIDENCE"), ("PASS", "", "INSUFFICIENT EVIDENCE")):
            repo.write("reports/e2e-trace-summary-release-demo.json", {"schema_version": "0.3.0", "gate_status": status, "source_sha": sha})
            got = haq_gate.evaluate(repo.path, repo.manifest(commit), "haq-policy.json")["ceiling"]
            print(f"  gate_status {status}, source_sha {'candidate' if sha == commit else 'older' if sha else 'absent'}: {got}")
            wrong += got != expected
    print(f"\n{'All outcomes as documented.' if not wrong else f'{wrong} unexpected outcomes.'}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
