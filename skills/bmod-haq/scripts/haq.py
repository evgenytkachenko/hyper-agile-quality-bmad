#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Hyper-Agile Quality deterministic tools. Reads the project; writes only validated reports to the output folder."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import haq_contract  # noqa: E402
import haq_gate  # noqa: E402
import haq_git  # noqa: E402

VERSION = "0.1.0-beta"


def sample(schema: dict):
    if "$ref" in schema:
        return sample(haq_contract.SCHEMA["$defs"][schema["$ref"].rsplit("/", 1)[1]])
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return "|".join(schema["enum"])
    kind = schema.get("type")
    kind = kind[0] if isinstance(kind, list) else kind
    if kind == "object":
        return {k: sample(v) for k, v in schema.get("properties", {}).items()}
    if kind == "array":
        return [sample(schema["items"])]
    return False if kind == "boolean" else "..."


def template(kind: str, root: Path) -> dict:
    out = sample({k: v for k, v in haq_contract.SCHEMA.items() if k in ("type", "properties")})
    repo = haq_git.identity(root)
    out.update(artifact_type=kind, details=sample(haq_contract.SCHEMA["$defs"][kind]),
               created_at=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               generator={"skill": f"haq-{kind}", "module_version": VERSION}, artifact_id=f"haq-{kind}-SLUG",
               validation_status={"state": "draft", "reviewed_by": None, "reviewed_at": None, "note": None},
               repository={"identity": repo["identity"], "base_commit": None, "head_commit": repo["head_commit"],
                           "dirty": repo["dirty"]} if repo["available"] else None)
    if kind == "release-confidence":
        out["details"]["manifest"] = {
            "candidate": "commit", "base": "commit", "release_stage": "|".join(haq_gate.STAGES),
            "expected_commits": ["commits a human or release record says belong in this release"],
            "open_defects": [{"id": "...", "severity": "critical|high|medium|low"}],
            "limitations": [{"statement": "...", "owner": "person or role"}],
            "rollback_plan": "path", "monitoring_plan": "path", "risk_assessment": "path to artifact.json"}
    return out


def load(name: str):
    path = Path(name)
    if path.stat().st_size > haq_gate.LIMIT:
        raise ValueError("input too large")
    return json.loads(path.read_text("utf-8"))


def emit(args, root: Path) -> int:
    data = load(args.file)
    if isinstance(data, dict):
        # Hashes are computed here, so a model cannot supply a wrong one.
        for s in data.get("sources", []) if isinstance(data.get("sources"), list) else []:
            if isinstance(s, dict) and isinstance(s.get("ref"), str):
                try:
                    s["sha256"] = hashlib.sha256(haq_gate.safe_file(root, s["ref"]).read_bytes()).hexdigest()
                except (haq_gate.GateError, OSError, ValueError):
                    s["sha256"] = None
        if (data.get("validation_status") or {}).get("state") != "draft":
            return report({"valid": False, "problems": ["agents write drafts only; a person records acceptance"]}, 1)
    problems = haq_contract.validate(data, root)
    if problems:
        return report({"valid": False, "problems": problems}, 1)
    out = Path(args.out).resolve()
    if not out.is_relative_to(root) or out == root:
        return report({"valid": False, "problems": ["the output folder must be inside the project"]}, 1)
    target = out / data["artifact_id"]
    if target.is_symlink() or target.exists():
        return report({"valid": False, "problems": [f"{data['artifact_id']} exists; choose a new artifact_id"]}, 1)
    target.mkdir(parents=True)
    (target / "artifact.json").write_text(json.dumps(data, indent=2) + "\n", "utf-8")
    (target / "report.md").write_text(haq_contract.render(data), "utf-8")
    return report({"valid": True, "json": str(target / "artifact.json"), "report": str(target / "report.md")}, 0)


def report(value: dict, code: int) -> int:
    print(json.dumps(value, indent=2))
    return code


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project-root", default=".")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("identity", help="repository, commit and whether it is modified")
    s = sub.add_parser("changeset", help="commits and files between two commits")
    s.add_argument("--base", required=True)
    s.add_argument("--head", required=True)
    s = sub.add_parser("gate", help="deterministic release ceiling from a manifest")
    s.add_argument("--manifest", required=True)
    s.add_argument("--policy", default="haq-policy.json", help="policy path inside the repository")
    s = sub.add_parser("template", help="empty draft for an artifact type")
    s.add_argument("type", choices=haq_contract.SCHEMA["properties"]["artifact_type"]["enum"])
    for name, text in (("validate", "check an artifact"), ("freshness", "has anything it relied on changed?")):
        s = sub.add_parser(name, help=text)
        s.add_argument("file")
    s = sub.add_parser("emit", help="validate a draft and write artifact.json and report.md")
    s.add_argument("file")
    s.add_argument("--out", required=True)
    args = p.parse_args(argv)
    root = Path(args.project_root).resolve()
    try:
        if args.command == "identity":
            found = haq_git.identity(root)
            return report(found, 0 if found["available"] else 3)
        if args.command == "changeset":
            return report(haq_git.changeset(root, args.base, args.head), 0)
        if args.command == "gate":
            found = haq_gate.evaluate(root, load(args.manifest), args.policy)
            return report(found, 0 if found["ceiling"].startswith("READY") else 2)
        if args.command == "template":
            return report(template(args.type, root), 0)
        if args.command == "emit":
            return emit(args, root)
        data = load(args.file)
        problems = haq_contract.validate(data, root)
        if args.command == "validate" or problems:
            return report({"valid": not problems, "problems": problems}, 1 if problems else 0)
        found = haq_contract.freshness(data, root)
        return report(found, 0 if found["state"] == "CURRENT" else 2)
    except Exception as error:  # fail closed, one line, no traceback or file contents
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
