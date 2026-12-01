# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Deterministic release ceiling. Reads evidence files itself; fails closed; approves nothing."""
from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import haq_git

STAGES = ["prototype", "internal-pilot", "early-access", "general-availability"]
ORDER = ["BLOCKED", "INSUFFICIENT EVIDENCE", "READY WITH EXPLICIT LIMITATIONS", "READY FOR HUMAN APPROVAL"]
LIMIT = 10 * 1024 * 1024
COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?\Z")


class GateError(Exception):
    pass


def safe_file(root: Path, name: str) -> Path:
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise GateError(f"path leaves the project: {name}")
    if not path.is_file():
        raise GateError(f"file not found: {name}")
    if path.stat().st_size > LIMIT:
        raise GateError(f"file too large: {name}")
    return path


def provenance(path: Path) -> str | None:
    """A sidecar names the commit and the hash of the exact file it vouches for."""
    side = path.with_name(path.name + ".provenance.json")
    if not side.is_file():
        return None
    try:
        data = json.loads(side.read_text("utf-8"))
        if data.get("sha256") != hashlib.sha256(path.read_bytes()).hexdigest():
            return None
        return data.get("commit")
    except (ValueError, AttributeError):
        return None


def read_junit(path: Path) -> dict:
    raw = path.read_bytes()
    if b"\0" in raw or b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise GateError("XML with DOCTYPE, ENTITY or a multi-byte encoding is refused")
    try:
        tree = ET.fromstring(raw)
    except ET.ParseError as error:
        raise GateError(f"not parseable XML: {error}") from error
    tests = {}
    for case in tree.iter("testcase"):
        name = "::".join(filter(None, [case.get("classname"), case.get("name")]))
        state = "passed"
        if case.find("failure") is not None or case.find("error") is not None:
            state = "failed"
        elif case.find("skipped") is not None:
            state = "skipped"
        if tests.get(name) != "failed":   # a repeated name must not hide a failure
            tests[name] = state
    commits = {p.get("value") for p in tree.iter("property") if p.get("name") in ("commit", "git_commit", "haq.commit")}
    # Counters that disagree with the cases mean the report was cut or edited.
    suites = [s for s in tree.iter("testsuite")]
    declared = sum(int(s.get("failures") or 0) + int(s.get("errors") or 0) for s in suites)
    failed = sum(s == "failed" for s in tests.values())
    if declared and not failed:
        failed = declared
    result = "failed" if failed else "passed" if "passed" in tests.values() else "no-tests"
    commit = commits.pop() if len(commits) == 1 else None if commits else provenance(path)
    return {"result": result, "commit": commit, "tests": tests}


def read_tea(path: Path) -> dict:
    data = json.loads(path.read_text("utf-8"))
    status = str(data.get("gate_status", "")).upper()
    result = {"PASS": "passed", "FAIL": "failed", "CONCERNS": "concerns"}.get(status, "not-evaluated")
    return {"result": result, "commit": data.get("source_sha") or provenance(path), "tests": {}}


def read_status(path: Path) -> dict:
    data = json.loads(path.read_text("utf-8"))
    result = {"passed": "passed", "failed": "failed"}.get(str(data.get("status", "")).lower(), "not-evaluated")
    return {"result": result, "commit": data.get("commit") or provenance(path), "tests": {}}


READERS = {"junit": read_junit, "tea-trace-summary": read_tea, "status-json": read_status}


def check_evidence(root: Path, spec: dict, candidate: str) -> dict:
    out = {"id": spec["id"], "path": spec.get("path"), "state": "missing", "tests": {}, "detail": ""}
    try:
        reader = READERS.get(spec.get("format", ""))
        if reader is None:
            raise GateError(f"unknown format {spec.get('format')!r}")
        read = reader(safe_file(root, spec["path"]))
    except (GateError, ValueError, AttributeError, KeyError, TypeError, OSError) as error:
        out["detail"] = str(error)
        return out
    out["tests"], out["commit"], result = read["tests"], read["commit"], read["result"]
    if not isinstance(out["commit"], str) or not COMMIT.match(out["commit"].lower()):
        out["state"] = "failed" if result == "failed" else "unverifiable"
        out["detail"] = "evidence does not carry a full commit id"
    elif out["commit"].lower() != candidate:
        out["state"] = "stale"
        out["detail"] = f"evidence is for {out['commit'][:12]}, result there: {result}"
    else:
        out["state"] = result
        skipped = [n for n, s in out["tests"].items() if s == "skipped"]
        if skipped:
            out["detail"] = f"{len(skipped)} skipped: {', '.join(skipped[:5])}"
    return out


def load_policy(root: Path, policy_path: str, candidate: str) -> tuple[dict | None, str]:
    raw = haq_git.show(root, candidate, policy_path)
    if raw is None:
        return None, f"no gate policy at {policy_path} in the candidate commit"
    try:
        policy = json.loads(raw)
        checks = policy["mandatory_checks"]
        if not (isinstance(checks, list) and checks and all(c["id"] and c["path"] and c["format"] for c in checks)):
            raise ValueError
        for item in policy.get("critical_workflows", []):
            if not (item["id"] and item["tests"]):
                raise ValueError
    except (ValueError, KeyError, TypeError):
        return None, "gate policy is not valid: mandatory_checks need id, path, format; workflows need id, tests"
    return policy, ""


def applies(item: dict, stage: str) -> bool:
    return stage in item.get("stages", STAGES)


def evaluate(root: Path, manifest: dict, policy_path: str) -> dict:
    """The highest outcome the evidence permits. A reviewer may go lower, never higher."""
    blocked, missing, limits, checks = [], [], [], []
    result = lambda: {"ceiling": "BLOCKED" if blocked else "INSUFFICIENT EVIDENCE" if missing
                      else "READY WITH EXPLICIT LIMITATIONS" if limits else "READY FOR HUMAN APPROVAL",
                      "candidate": candidate, "release_stage": stage, "blocked": blocked,
                      "insufficient": missing, "limitations": limits,
                      "checks": [{k: v for k, v in c.items() if k != "tests"} for c in checks]}
    candidate, stage = None, manifest.get("release_stage")
    if stage not in STAGES:
        missing.append("release_stage is not declared")
        stage = None
    try:
        candidate = haq_git.resolve(root, str(manifest.get("candidate", "")))
        base = haq_git.resolve(root, str(manifest.get("base", "")))
    except haq_git.GitError:
        missing.append("candidate or base commit cannot be resolved")
        return result()
    policy, problem = load_policy(root, policy_path, candidate)
    change = haq_git.changeset(root, base, candidate)
    if policy is None:
        missing.append(problem)
        return result()
    if stage is None:
        return result()
    if not change["commits"]:
        missing.append("base..candidate contains no commits")
    if any(f["path"] == policy_path for f in change["files"]):
        missing.append("the candidate changes its own gate policy; that change needs independent review")

    for spec in policy["mandatory_checks"]:
        if not applies(spec, stage):
            continue
        found = check_evidence(root, spec, candidate)
        checks.append({**found, "mandatory": True})
        line = f"mandatory check {spec['id']}: {found['state']}" + (f" ({found['detail']})" if found["detail"] else "")
        if found["state"] == "failed":
            blocked.append(line)
        elif found["state"] != "passed":
            missing.append(line)
        elif found["detail"]:
            limits.append(line)
    for spec in policy.get("advisory_checks", []):
        if applies(spec, stage):
            found = check_evidence(root, spec, candidate)
            checks.append({**found, "mandatory": False})
            if found["state"] != "passed":
                limits.append(f"advisory check {spec['id']}: {found['state']}")

    current = {}
    for c in checks:
        if c["state"] == "passed" or c["state"] == "failed":
            for name, state in c["tests"].items():
                current[name] = "failed" if "failed" in (state, current.get(name)) else state
    for flow in policy.get("critical_workflows", []):
        if applies(flow, stage):
            absent = [t for t in flow["tests"] if current.get(t) != "passed"]
            if absent:
                missing.append(f"critical workflow {flow['id']}: no passing result on the candidate for {', '.join(absent)}")

    expected = manifest.get("expected_commits")
    if not isinstance(expected, list) or not expected:
        missing.append("expected_commits is not declared, so release scope cannot be confirmed")
    else:
        unexpected = [c for c in change["commits"] if not any(len(str(e)) >= 7 and c["commit"].startswith(str(e)) for e in expected)]
        for c in unexpected:
            missing.append(f"unexpected change in the candidate: {c['commit'][:12]}")
        for e in expected:
            if not any(c["commit"].startswith(str(e)) for c in change["commits"]):
                missing.append(f"expected commit is not in the candidate: {str(e)[:12]}")

    for d in manifest.get("open_defects", []):
        severity = d.get("severity")
        if severity in ("critical", "high"):
            blocked.append(f"open {severity} defect {d.get('id')}")
        else:
            limits.append(f"open {severity or 'unrated'} defect {d.get('id')}")
    for item in manifest.get("limitations", []):
        (limits if item.get("owner") else missing).append(
            f"limitation: {item.get('statement')} (owner: {item.get('owner') or 'none, so not accepted'})")

    if stage in STAGES[2:]:
        for key in ("rollback_plan", "monitoring_plan"):
            try:
                if not safe_file(root, str(manifest.get(key) or "")).read_text("utf-8").strip():
                    raise GateError("empty")
            except (GateError, OSError, ValueError):
                missing.append(f"{key} is missing for {stage}")
    need_risk = policy.get("risk_assessment_required_from", "early-access")
    if STAGES.index(stage) >= (STAGES.index(need_risk) if need_risk in STAGES else 0):
        problem = risk_problem(root, manifest.get("risk_assessment"), stage, candidate)
        if problem:
            missing.append(problem)
    return result()


def risk_problem(root: Path, name: str | None, stage: str, candidate: str) -> str | None:
    import haq_contract
    if not name:
        return f"no risk assessment supplied for {stage}"
    try:
        data = json.loads(safe_file(root, name).read_text("utf-8"))
        problems = haq_contract.validate(data, root)
    except (GateError, ValueError, OSError) as error:
        return f"risk assessment unreadable: {error}"
    if problems or data.get("artifact_type") != "risk-assessment":
        return "risk assessment is not a valid haq risk-assessment artifact"
    if data["release_stage"] not in STAGES or STAGES.index(data["release_stage"]) < STAGES.index(stage):
        return f"risk assessment covers {data['release_stage']}, not {stage}: stronger controls were not assessed"
    if data["validation_status"]["state"] != "accepted":
        return "risk assessment has not been accepted by a reviewer"
    if not data["repository"] or data["repository"]["head_commit"] != candidate:
        return "risk assessment was made for a different commit"
    if haq_contract.freshness(data, root)["state"] != "CURRENT":
        return "risk assessment sources changed since it was made"
    return None
