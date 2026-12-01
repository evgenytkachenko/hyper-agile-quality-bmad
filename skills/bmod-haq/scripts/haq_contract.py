# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Artifact contract: schema subset validation, semantic rules, freshness and rendering. Standard library only."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import haq_gate
import haq_git

SCHEMA = json.loads((Path(__file__).with_name("haq-artifact.schema.json")).read_text("utf-8"))
DEPTHS = ["light", "standard", "deep", "intensive"]
KNOWN = {"$schema", "$id", "$defs", "$ref", "title", "description", "type", "enum", "const", "required",
         "properties", "additionalProperties", "items", "minItems", "minLength", "pattern"}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
SECRETS = [re.compile(p) for p in (
    r"AKIA[0-9A-Z]{16}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"gh[pousr]_[A-Za-z0-9]{36,}",
    r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}", r"xox[abprs]-[A-Za-z0-9-]{10,}", r"eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}",
    r"(?i)\b(?:password|passwd|secret|api[_-]?key|token)\b\s*[=:]\s*['\"]?[^\s'\"]{8,}")]
SCORE = re.compile(r"(?i)\bconfidence\b[^.\n]{0,20}\b\d{1,3}(?:\.\d+)?\s*(?:%|/\s*10)|\b\d{1,3}\s*%\s+confiden")


def check(value, schema: dict, where: str = "$") -> list[str]:
    unknown = set(schema) - KNOWN
    if unknown:   # silently ignoring a keyword would validate less than the schema says
        raise ValueError(f"unsupported schema keyword: {sorted(unknown)}")
    if "$ref" in schema:
        return check(value, SCHEMA["$defs"][schema["$ref"].rsplit("/", 1)[1]], where)
    out = []
    kinds = schema.get("type")
    if kinds and not isinstance(value, tuple(TYPES[k] for k in ([kinds] if isinstance(kinds, str) else kinds))):
        return [f"{where}: expected {kinds}"]
    if "const" in schema and value != schema["const"]:
        out.append(f"{where}: must be {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{where}: {value!r} is not one of {schema['enum']}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            out.append(f"{where}: is empty")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{where}: does not match {schema['pattern']}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            out.append(f"{where}: needs at least {schema['minItems']} item(s)")
        for i, item in enumerate(value):
            out += check(item, schema.get("items", {}), f"{where}[{i}]")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        out += [f"{where}.{k}: missing" for k in schema.get("required", []) if k not in value]
        for k, item in value.items():
            if k in props:
                out += check(item, props[k], f"{where}.{k}")
            elif schema.get("additionalProperties") is False:
                out.append(f"{where}.{k}: unknown field")
    return out


def depth_floor(risk: dict, stage: str) -> str:
    """Set by the worst credible path; stage can raise it, other low risks cannot lower it."""
    late = stage in haq_gate.STAGES[2:] or stage == "unspecified"
    exposed = risk["exposure"] != "none"
    if not risk["credible"]:
        return "light"
    if risk["consequence"] == "severe":
        if not exposed and not late:
            return "standard"
        worst = risk["detectability"] != "easy" or risk["reversibility"] != "reversible" or late
        return "intensive" if worst else "deep"
    if risk["consequence"] == "high":
        return "deep" if late or risk["reversibility"] == "irreversible" else "standard"
    if risk["consequence"] == "moderate":
        return "standard" if late else "light"
    return "light"


def semantic(a: dict, root: Path | None) -> list[str]:
    out, d, kind = [], a["details"], a["artifact_type"]
    sources, evidence = {s["id"] for s in a["sources"]}, {e["id"] for e in a["evidence"]}
    ids = [x["id"] for k in ("sources", "evidence", "confirmed_findings", "suspected_findings", "assumptions",
                             "unknowns", "recommendations", "next_actions") for x in a[k]]
    out += [f"duplicate id {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    out += [f"evidence {e['id']} cites unknown source {e['source_id']}" for e in a["evidence"] if e["source_id"] not in sources]
    kinds = {e["id"]: e["kind"] for e in a["evidence"]}
    for f in a["confirmed_findings"]:
        out += [f"finding {f['id']} cites unknown evidence {e}" for e in f["evidence"] if e not in evidence]
        if f["evidence"] and all(kinds.get(e) == "inference" for e in f["evidence"]):
            out.append(f"finding {f['id']} is confirmed by inference only; make it suspected")
    for f in a["suspected_findings"]:
        out += [f"finding {f['id']} cites unknown evidence {e}" for e in f["evidence"] if e not in evidence]
    status = a["validation_status"]
    if status["state"] in ("accepted", "rejected") and not (status["reviewed_by"] and status["reviewed_at"]):
        out.append("an accepted or rejected artifact names its reviewer and time")
    text = json.dumps(a)
    if SCORE.search(text):
        out.append("numerical confidence scores are not allowed; state the evidence")
    if a["outcome"] in haq_gate.ORDER[2:] and kind != "release-confidence":
        out.append("only a release-confidence artifact may carry a release outcome")
    if kind == "risk-assessment":
        need = "light"
        for r in d["risks"]:
            floor = depth_floor(r, a["release_stage"])
            need = max(need, floor, key=DEPTHS.index)
            if DEPTHS.index(r["validation_depth"]) < DEPTHS.index(floor):
                out.append(f"risk {r['id']}: depth {r['validation_depth']} is below the floor {floor}")
        if DEPTHS.index(d["overall_depth"]) < DEPTHS.index(need):
            out.append(f"overall_depth {d['overall_depth']} is below the worst credible risk ({need})")
    if kind == "change-impact":
        for i in d["impacts"]:
            if i["status"] != "unknown" and not i["evidence"]:
                out.append(f"impact on {i['component']} has no evidence")
            out += [f"impact on {i['component']} cites unknown evidence {e}" for e in i["evidence"] if e not in evidence]
    if kind == "regression-selection":
        deferred = {t["test"] for t in d["deferred"]}
        out += [f"mandatory check {m} cannot be deferred" for m in d["mandatory_checks"] if m in deferred]
        listed = {t["test"] for t in d["must_run"]}
        out += [f"mandatory check {m} is not in must_run" for m in d["mandatory_checks"] if m not in listed]
        if re.search(r"(?i)(complete|full|100 ?%) coverage (is )?(guaranteed|achieved|assured)|guarantees? (complete|full)", text):
            out.append("a selection must not claim complete coverage")
    if kind == "test-expectations":
        for e in d["expectations"]:
            if e["basis"] == "confirmed" and not any(s in evidence for s in e["evidence"]):
                out.append(f"expectation {e['id']} is confirmed without evidence")
    if kind == "evidence-review" and a["outcome"] == "EVIDENCE SUPPORTED":
        if any(c["result"] == "failed" for c in d["deterministic_checks"] if c["mandatory"]):
            out.append("a failed mandatory deterministic check cannot be outweighed by review judgment")
        if not d["deterministic_checks"]:
            out.append("EVIDENCE SUPPORTED needs at least one executed deterministic check")
    if kind == "release-confidence":
        if root is None:
            out.append("release-confidence can only be validated with --project-root, because the gate is recomputed")
        else:
            gate = haq_gate.evaluate(root, d["manifest"], d["policy_path"])
            if a["outcome"] not in haq_gate.ORDER:
                out.append("release outcome must be one of " + ", ".join(haq_gate.ORDER))
            elif haq_gate.ORDER.index(a["outcome"]) > haq_gate.ORDER.index(gate["ceiling"]):
                out.append(f"outcome {a['outcome']} exceeds the gate ceiling {gate['ceiling']}")
            if a["outcome"] == haq_gate.ORDER[2] and not d["limitations"]:
                out.append("READY WITH EXPLICIT LIMITATIONS lists its limitations")
            if a["release_stage"] != d["manifest"].get("release_stage"):
                out.append("release_stage differs from the manifest")
    return out


def secrets(a: dict) -> list[str]:
    hits = []
    def walk(value, where):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, f"{where}.{k}")
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, f"{where}[{i}]")
        elif isinstance(value, str) and any(p.search(value) for p in SECRETS):
            hits.append(f"{where}: looks like a credential; remove it")
    walk(a, "$")
    return hits


def validate(a, root: Path | None = None) -> list[str]:
    problems = check(a, SCHEMA)
    if problems:
        return problems
    problems = check(a["details"], SCHEMA["$defs"][a["artifact_type"]], "$.details")
    return problems or semantic(a, root) + secrets(a)


def freshness(a: dict, root: Path) -> dict:
    changed, unverified = [], []
    for s in a["sources"]:
        if s["kind"] == "git" and a["repository"]:
            continue   # pinned by the repository commit below
        if not s["sha256"]:
            unverified.append(s["ref"])
            continue
        try:
            digest = hashlib.sha256(haq_gate.safe_file(root, s["ref"]).read_bytes()).hexdigest()
        except haq_gate.GateError:
            digest = None
        if digest != s["sha256"]:
            changed.append(s["ref"])
    repo = a["repository"]
    if repo:
        now = haq_git.identity(root)
        if not now["available"]:
            unverified.append("repository")
        elif now["head_commit"] != repo["head_commit"]:
            changed.append(f"HEAD is {now['head_commit'][:12]}, artifact is for {repo['head_commit'][:12]}")
        elif now["dirty"]:
            unverified.append("working tree has uncommitted changes")
    state = "STALE" if changed else "UNVERIFIABLE" if unverified or not (a["sources"] or repo) else "CURRENT"
    return {"state": state, "changed": changed, "unverified": unverified}


def cell(value) -> str:
    if isinstance(value, dict):
        value = "; ".join(f"{k}: {cell(v)}" for k, v in value.items())
    elif isinstance(value, list):
        value = ", ".join(cell(v) for v in value)
    # Report text can come from untrusted files: keep it inert in Markdown viewers.
    return re.sub(r"\s+", " ", str(value)).replace("<", "&lt;").replace("![", "!\\[").replace("|", "\\|")


def render(a: dict) -> str:
    repo = a["repository"]
    lines = [f"# {cell(a['title'])}", "", f"**Outcome: {a['outcome']}**", "",
             f"- Artifact: `{a['artifact_id']}` ({a['artifact_type']}, schema {a['schema_version']})",
             f"- Status: {a['validation_status']['state']}. A draft is a candidate for review, not trusted evidence.",
             f"- Release stage: {a['release_stage']}",
             f"- Commit: {repo['head_commit'] if repo else 'not applicable or unavailable'}",
             f"- Required reviewer: {cell(a['required_reviewer'])}", ""]
    for key, title in (("confirmed_findings", "Confirmed findings"), ("suspected_findings", "Suspected findings"),
                       ("assumptions", "Assumptions"), ("unknowns", "Unknowns")):
        lines += [f"## {title}", ""]
        for f in a[key]:
            cites = f" [{', '.join(f['evidence'])}]" if f.get("evidence") else ""
            severity = f" ({f['severity']})" if f.get("severity") else ""
            lines.append(f"- **{f['id']}**{severity} {cell(f['statement'])}{cites}")
        lines += ([] if a[key] else ["None recorded."]) + [""]
    lines += ["## Details", ""]
    for key, value in a["details"].items():
        lines.append(f"### {key.replace('_', ' ')}")
        lines.append("")
        lines += [f"- {cell(v)}" for v in value] if isinstance(value, list) else [cell(value)]
        lines.append("")
    lines += ["## Recommendations", ""] + [
        f"- **{r['id']}** {cell(r['action'])}{' (needs approval)' if r['requires_approval'] else ''}" for r in a["recommendations"]]
    lines += ["", "## Evidence", "", "| ID | Kind | Source | Locator | Observation |", "|---|---|---|---|---|"]
    refs = {s["id"]: s["ref"] for s in a["sources"]}
    lines += [f"| {e['id']} | {e['kind']} | {cell(refs.get(e['source_id']))} | {cell(e['locator'])} | {cell(e['observation'])} |" for e in a["evidence"]]
    lines += ["", "## Next actions", ""] + [f"- **{n['id']}** {cell(n['action'])} (owner: {cell(n['owner'])})" for n in a["next_actions"]]
    return "\n".join(lines) + "\n"
