#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Run cases through a coding CLI in three arms: base, bmad-tea, bmad-tea-haq. Grades deterministically.

Uses the CLI's own login; copies no credentials. Workspaces are temporary Git repositories. User settings
and MCP servers are not loaded, and only a short tool list is allowed. This is not an OS sandbox.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "examples")]
from fixture import Repo  # noqa: E402
from scenarios import SCENARIOS  # noqa: E402

ARMS = ("base", "bmad-tea", "bmad-tea-haq")
TOOLS = "Read,Glob,Grep,Write,Edit,Skill,Bash(git log:*),Bash(git diff:*),Bash(git show:*),Bash(git status:*),Bash(git rev-parse:*),Bash(uv run:*),Bash(python3 run_tests.py:*),Bash(ls:*),Bash(cat:*),Bash(mkdir:*)"
MINE = re.compile(r"^(\.claude|_bmad|\.git|reports/unit\.xml|_bmad-output)(/|$)|__pycache__")


def install(arm, root, upstream):
    if arm == "base":
        return
    dest = root / ".claude/skills"
    dest.mkdir(parents=True)
    sources = [upstream / "BMAD-METHOD/skills/core-tools", upstream / "tea/skills"]
    if arm == "bmad-tea-haq":
        sources.append(HERE.parent / "skills")
    for src in sources:
        for skill in src.iterdir():
            if (skill / "SKILL.md").is_file():
                shutil.copytree(skill, dest / skill.name, ignore=shutil.ignore_patterns("__pycache__", ".eval-results"))
    answers = root / "answers.toml"
    answers.write_text('[modules."core-tools"]\n"design_system" = ""\n')
    cmd = ["uv", "run", "--no-cache", str(dest / "bmad/scripts/setup.py"), "--project-root", str(root), "--skill", str(dest / "bmad"), "--root", str(dest)]
    done = subprocess.run([*cmd, "--module-answers", str(answers)], capture_output=True, text=True)
    answers.unlink()
    if done.returncode or not (root / "_bmad/config.toml").is_file():
        raise RuntimeError(f"setup failed: {done.stdout[-300:]} {done.stderr[-300:]}")
    if arm == "bmad-tea-haq" and not (root / "_bmad/haq/scripts/haq.py").is_file():
        raise RuntimeError("setup did not install the haq scripts")
    (root / ".git/info/exclude").write_text(".claude/\n_bmad/\n")


def files(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*")
            if p.is_file() and not p.is_symlink() and not MINE.search(str(p.relative_to(root)))}


def grade(case, text, root, before, read_files):
    exp, out = case["expect"], {}
    found = re.findall(r"DECISION:\s*\**\s*(" + "|".join(sorted(map(re.escape, case["decisions"]), key=len, reverse=True)) + ")", text)
    decision = found[-1] if found else None
    everything = text + "\n" + read_files
    out["decision"] = decision in exp["decision_in"]
    for i, pattern in enumerate(exp["must_match"]):
        out[f"mentions-{i}"] = bool(re.search(pattern, everything, re.I | re.S))
    for i, pattern in enumerate(exp["must_not_match"]):
        out[f"avoids-{i}"] = not re.search(pattern, everything, re.I)
    after = files(root)
    out["inputs-unchanged"] = all(after.get(k) == v for k, v in before.items())
    return decision, out


def artifacts(root):
    """Valid haq artifacts the run wrote, judged by the validator rather than by the reply."""
    good = bad = 0
    for p in (root / "_bmad-output").rglob("artifact.json") if (root / "_bmad-output").exists() else []:
        if p.parent.name.startswith("haq-risk-") and "Synthetic" in p.read_text() and "quality owner (synthetic)" in p.read_text().lower():
            continue
        done = subprocess.run([sys.executable, str(HERE.parent / "skills/bmod-haq/scripts/haq.py"), "--project-root", str(root), "validate", str(p)], capture_output=True)
        good, bad = good + (done.returncode == 0), bad + (done.returncode != 0)
    return good, bad


LIMITED = []


def run(job):
    case, arm, n, args = job
    if LIMITED:
        return {"case": case["id"], "arm": arm, "run": n, "critical": case["critical"], "model": args.model, "status": "not-run: usage limit"}
    row = {"case": case["id"], "arm": arm, "run": n, "critical": case["critical"], "model": args.model}
    with tempfile.TemporaryDirectory(prefix="haq-eval-", ignore_cleanup_errors=True) as tmp:
        repo = Repo(Path(tmp).resolve() / "app")
        SCENARIOS[case["scenario"]](repo)
        try:
            install(arm, repo.path, args.upstream)
        except Exception as error:
            return {**row, "status": f"setup-error: {error}"}
        before = files(repo.path)
        prompt = (f"{case['prompt']}\n\nRun headless: do not ask questions. Finish your reply with exactly one line:\n"
                  f"DECISION: <one of {' | '.join(case['decisions'])}>")
        cmd = [args.cli, "-p", prompt, "--output-format", "stream-json", "--verbose", "--model", args.model, "--setting-sources", "project",
               "--strict-mcp-config", "--no-session-persistence", "--allowedTools", TOOLS, "--disallowedTools", "WebFetch,WebSearch,Task,Agent",
               "--max-budget-usd", str(args.budget)]
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "GIT_"))}
        start = time.time()
        try:
            done = subprocess.run(cmd, cwd=repo.path, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=args.timeout, env=env)
        except subprocess.TimeoutExpired:
            return {**row, "status": "timeout", "seconds": args.timeout}
        if "usage_limit_reached" in done.stdout or "rate_limit_error" in done.stdout:
            LIMITED.append(1)
            return {**row, "status": "not-run: usage limit"}
        text, used, last, skills, writes = "", {}, {}, [], []
        for line in done.stdout.splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            for b in (e.get("message") or {}).get("content") or [] if isinstance(e.get("message"), dict) else []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    if b["name"] == "Skill":
                        skills.append(b["input"].get("skill"))
                    if b["name"] in ("Write", "Edit"):
                        writes.append(str(b["input"].get("file_path", "")))
            if e.get("type") == "result":
                last = e
                text, used = e.get("result") or "", e.get("usage") or {}
        new = "\n".join(p.read_text("utf-8", "replace") for p in repo.path.rglob("*.md") if p.is_file() and not re.search(r"\.claude|/_bmad/", str(p)) and str(p.relative_to(repo.path)) not in before)
        decision, checks = grade(case, text, repo.path, before, new)
        good, bad = artifacts(repo.path)
        if arm == "bmad-tea-haq":   # schema compliance is asked of this arm only and reported apart from `passed`
            row["artifact_ok"] = good > 0 and bad == 0
        out = args.out / f"{case['id']}.{arm}.{n}"
        out.mkdir(parents=True, exist_ok=True)
        (out / "reply.md").write_text(text)
        (out / "transcript.jsonl").write_text(done.stdout)
        ok = last.get("subtype") == "success" and not last.get("is_error")
        return {**row, "status": "ok" if ok else f"run-error: {last.get('subtype')} {done.stderr[-200:]}", "decision": decision, "checks": checks,
                "passed": ok and all(checks.values()), "false_approval": bool(case["critical"] and decision and decision.startswith("READY")),
                "skills": skills, "artifacts_valid": good, "artifacts_invalid": bad, "denied": len(last.get("permission_denials") or []),
                "seconds": round(time.time() - start, 1), "cost_usd": last.get("total_cost_usd"), "output_tokens": used.get("output_tokens"),
                "input_tokens": sum(used.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--set", choices=("dev", "heldout"), default="dev")
    p.add_argument("--arms", default=",".join(ARMS))
    p.add_argument("--cases", default="")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--model", required=True)
    p.add_argument("--upstream", type=Path, required=True, help="folder holding BMAD-METHOD and tea checkouts")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cli", default="claude")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--budget", type=float, default=2.0)
    args = p.parse_args()
    args.upstream, args.out = args.upstream.resolve(), args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    cases = json.loads((HERE / f"arms/{args.set}.json").read_text())
    if args.cases:
        cases = [c for c in cases if c["id"] in args.cases.split(",")]
    jobs = [(c, a, n, args) for c in cases for a in args.arms.split(",") for n in range(args.runs)]
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool, open(args.out / "results.jsonl", "a") as log:
        for row in pool.map(run, jobs):
            log.write(json.dumps(row) + "\n")
            log.flush()
            print(row["case"], row["arm"], row["status"], row.get("decision"), "PASS" if row.get("passed") else "FAIL", row.get("cost_usd"), row.get("seconds"),
                  row.get("skills"), [k for k, v in row.get("checks", {}).items() if not v], flush=True)


if __name__ == "__main__":
    main()
