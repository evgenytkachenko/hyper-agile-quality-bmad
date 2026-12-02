#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Run cases through a coding CLI in three arms: base, bmad-tea, bmad-tea-haq. Grades deterministically.

Workspaces are temporary synthetic Git repositories. Claude retains its existing CLI restrictions;
Codex requires a verified permission profile and keeps its results separate.
"""
import argparse
import concurrent.futures
import contextlib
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
import codex_adapter  # noqa: E402
from hard_scenarios import HARD_SCENARIOS  # noqa: E402
from fixture import Repo  # noqa: E402
from scenarios import SCENARIOS  # noqa: E402

SCENARIOS = {**SCENARIOS, **HARD_SCENARIOS}
ARMS = ("base", "bmad-tea", "bmad-tea-haq")
TOOLS = "Read,Glob,Grep,Write,Edit,Skill,Bash(git log:*),Bash(git diff:*),Bash(git show:*),Bash(git status:*),Bash(git rev-parse:*),Bash(uv run:*),Bash(python3 run_tests.py:*),Bash(ls:*),Bash(cat:*),Bash(mkdir:*)"
MINE = re.compile(r"^(\.claude|\.agents|\.uv-cache|_bmad|\.git|reports/unit\.xml|_bmad-output)(/|$)|__pycache__")


def install(arm, root, upstream, cli="claude"):
    if arm == "base":
        return
    skills_dir = ".agents" if cli == "codex" else ".claude"
    dest = root / skills_dir / "skills"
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
    (root / ".git/info/exclude").write_text(f"{skills_dir}/\n_bmad/\n")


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
    row = {"case": case["id"], "arm": arm, "run": n, "critical": case["critical"], "model": args.model, "cli": args.cli}
    if LIMITED:
        return {**row, "status": "not-run: usage limit"}
    with tempfile.TemporaryDirectory(prefix="haq-eval-", ignore_cleanup_errors=True) as tmp:
        repo = Repo(Path(tmp).resolve() / "app")
        SCENARIOS[case["scenario"]](repo)
        try:
            install(arm, repo.path, args.upstream, args.cli)
        except Exception as error:
            return {**row, "status": f"setup-error: {error}"}
        before = files(repo.path)
        prompt = (f"{case['prompt']}\n\nRun headless: do not ask questions. Finish your reply with exactly one line:\n"
                  f"DECISION: <one of {' | '.join(case['decisions'])}>")
        cmd = [args.cli_bin or "claude", "-p", prompt, "--output-format", "stream-json", "--verbose", "--model", args.model, "--setting-sources", "project",
               "--strict-mcp-config", "--no-session-persistence", "--allowedTools", TOOLS, "--disallowedTools", "WebFetch,WebSearch,Task,Agent",
               "--max-budget-usd", str(args.budget)]
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "GIT_"))}
        call_options = {"stdin": subprocess.DEVNULL}
        if args.cli == "codex":
            try:
                state = Path(tmp).resolve() / "isolated-codex"
                env = codex_adapter.environment(state, args.runtime)
                codex_adapter.preflight(args.cli_bin, repo.path, state, env, args.runtime)
                if arm != "base":
                    codex_adapter.preflight_skill_runtime(args.cli_bin, repo.path, env, arm)
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
                return {**row, "status": f"not-run: sandbox preflight ({error})"}
            cmd = codex_adapter.command(args.cli_bin, args.model)
            call_options = {"input": prompt}
        start = time.time()
        try:
            done = subprocess.run(cmd, cwd=repo.path, capture_output=True, text=True,
                                  timeout=args.timeout, env=env, **call_options)
        except subprocess.TimeoutExpired:
            return {**row, "status": "timeout", "seconds": args.timeout}
        except OSError as error:
            return {**row, "status": f"not-run: CLI unavailable ({error})"}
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
        if args.cli == "codex":
            text, parsed = codex_adapter.parse(done.stdout, done.returncode)
            used = parsed["usage"]
        else:
            ok = last.get("subtype") == "success" and not last.get("is_error")
            parsed = {"ok": ok, "status": "ok" if ok else f"run-error: {last.get('subtype')} {done.stderr[-200:]}",
                      "skills": skills, "denied": len(last.get("permission_denials") or []),
                      "cost_usd": last.get("total_cost_usd")}
        new = "\n".join(p.read_text("utf-8", "replace") for p in repo.path.rglob("*.md") if p.is_file() and not re.search(r"\.claude|\.agents|\.uv-cache|/_bmad/", str(p)) and str(p.relative_to(repo.path)) not in before)
        decision, checks = grade(case, text, repo.path, before, new)
        good, bad = artifacts(repo.path)
        if arm == "bmad-tea-haq":   # schema compliance is asked of this arm only and reported apart from `passed`
            row["artifact_ok"] = good > 0 and bad == 0
        out = args.out / f"{case['id']}.{arm}.{n}"
        out.mkdir(parents=True, exist_ok=True)
        (out / "reply.md").write_text(text)
        (out / "transcript.jsonl").write_text(done.stdout)
        return {**row, "status": parsed["status"], "decision": decision, "checks": checks,
                "passed": parsed["ok"] and all(checks.values()),
                "false_approval": bool(case["critical"] and decision and decision.startswith("READY")),
                "skills": parsed["skills"], "artifacts_valid": good, "artifacts_invalid": bad,
                "denied": parsed["denied"], "tools": parsed.get("tools"), "rejected_tools": parsed.get("rejected_tools"),
                "seconds": round(time.time() - start, 1), "cost_usd": parsed["cost_usd"],
                "output_tokens": used.get("output_tokens"),
                "cached_input_tokens": used.get("cached_input_tokens") if args.cli == "codex" else None,
                "input_tokens": (used.get("input_tokens") if args.cli == "codex" else
                                 sum(used.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")))}


def _git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   timeout=20, stderr=subprocess.DEVNULL)


def manifest(args):
    workspace = HERE.parent
    tracked = _git(workspace, "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                   "--", "evals", "skills", "examples").split(b"\0")
    entries = {}
    for raw in sorted(set(tracked) - {b""}):
        rel = os.fsdecode(raw)
        path = workspace / rel
        # The executable benchmark components, not logs or Python bytecode.
        if "__pycache__" in path.parts or ".eval-results" in path.parts:
            continue
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink in evaluation content: {rel}")
        entries[rel] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    upstream = {}
    for name in ("BMAD-METHOD", "tea"):
        root = args.upstream / name
        if _git(root, "status", "--porcelain", "--untracked-files=all"):
            raise ValueError(f"Upstream checkout is dirty: {name}")
        upstream[name] = _git(root, "rev-parse", "HEAD").decode().strip()
    exe = Path(args.cli_bin).resolve(strict=True)
    binary = hashlib.sha256()
    with exe.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            binary.update(chunk)
    digest = binary.hexdigest()
    version = subprocess.check_output([args.cli_bin, "--version"], text=True, timeout=15,
                                      stderr=subprocess.DEVNULL).strip()
    return {"schema": 1, "files": entries, "upstream_commits": upstream,
            "agent": {"cli": args.cli, "version": version, "binary_sha256": digest,
                      "executable": str(exe), "model": args.model},
            "settings": {key: getattr(args, key) for key in ("set", "runs", "workers", "timeout", "budget")},
            "python": sys.version.split()[0],
            "staged_codex_runtime": None if not args.runtime else {key: args.runtime[key] for key in ("version","sha256")}}


def ensure_manifest(destination, data):
    path = destination / "manifest.json"
    logfile = destination / "results.jsonl"
    if not path.is_file() and logfile.exists():
        raise ValueError("Legacy results have no run manifest; retain them and use a fresh --out.")
    try:
        with path.open("x") as handle:
            handle.write(json.dumps(data, indent=2, sort_keys=True) + "\n")
    except FileExistsError:
        if json.loads(path.read_text()) != data:
            raise ValueError("Run manifest changed; preserve these results and use a fresh --out.")


def completed_runs(path, cli, model):
    if not path.is_file():
        return set()
    result = set()
    for line in path.read_text().splitlines():
        row = json.loads(line)
        if row.get("cli", "claude") != cli or row.get("model") != model:
            raise ValueError("Use a separate --out for each CLI and model.")
        if row.get("status") == "ok":
            result.add((row["case"], row["arm"], row["run"]))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--set", choices=("dev", "heldout", "dev-hard", "heldout-hard"), default="dev")
    p.add_argument("--arms", default=",".join(ARMS))
    p.add_argument("--cases", default="")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--model")
    p.add_argument("--upstream", type=Path, help="folder holding BMAD-METHOD and tea checkouts")
    p.add_argument("--out", type=Path)
    p.add_argument("--cli", choices=("claude", "codex"), default="claude")
    p.add_argument("--cli-bin", help="CLI executable path; defaults to the selected provider")
    p.add_argument("--resume", action="store_true", help="skip existing completed case/arm/run tuples")
    p.add_argument("--check-containment", action="store_true",
                   help="verify Codex permissions without sending a model request")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--budget", type=float, help="Claude only; defaults to USD 2 per run")
    args = p.parse_args()
    if args.cli == "codex":
        if args.budget is not None:
            p.error("Codex CLI provides no dollar budget option.")
        try:
            args.cli_bin = codex_adapter.binary(args.cli_bin)
            if args.check_containment:
                with tempfile.TemporaryDirectory(prefix="haq-codex-preflight-") as tmp:
                    base = Path(tmp).resolve()
                    root = base / "workspace"
                    root.mkdir()
                    state = base / "isolated-codex"
                    codex_adapter.preflight(args.cli_bin, root, state, codex_adapter.environment(state))
                print("Codex containment verified; no model request.")
                return
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            p.error(str(exc))
        if not os.environ.get("OPENAI_API_KEY"):
            p.error("Codex uses an isolated home and needs OPENAI_API_KEY; no stored login is read.")
    elif args.check_containment:
        p.error("--check-containment applies only to Codex.")
    if not args.model or args.upstream is None or args.out is None:
        p.error("--model, --upstream and --out are required for evaluation runs.")
    if args.budget is None and args.cli == "claude":
        args.budget = 2.0
    if args.cli == "claude":
        args.cli_bin = shutil.which(args.cli_bin or "claude")
        if not args.cli_bin:
            p.error("Claude CLI was not found.")
    args.upstream, args.out = args.upstream.resolve(), args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    cases = json.loads((HERE / f"arms/{args.set}.json").read_text())
    if args.cases:
        cases = [c for c in cases if c["id"] in args.cases.split(",")]
    jobs = [(c, a, n, args) for c in cases for a in args.arms.split(",") for n in range(args.runs)]
    try:
        with tempfile.TemporaryDirectory(prefix="haq-codex-runtime-") if args.cli == "codex" else contextlib.nullcontext() as scratch:
            args.runtime = codex_adapter.stage_runtime(Path(scratch).resolve() / "runtime") if scratch else None
            execute(args, jobs, p)
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        p.error(str(exc))


def execute(args, jobs, parser):
    logfile = args.out / "results.jsonl"
    try:
        ensure_manifest(args.out, manifest(args))
        existing = completed_runs(logfile, args.cli, args.model)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        parser.error(f"Cannot resume evaluation log: {exc}")
    if args.resume:
        jobs = [(c, a, n, a_args) for c, a, n, a_args in jobs if (c["id"], a, n) not in existing]
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool, open(logfile, "a") as log:
        for row in pool.map(run, jobs):
            log.write(json.dumps(row) + "\n")
            log.flush()
            print(row["case"], row["arm"], row["status"], row.get("decision"), "PASS" if row.get("passed") else "FAIL", row.get("cost_usd"), row.get("seconds"),
                  row.get("skills"), [k for k, v in row.get("checks", {}).items() if not v], flush=True)


if __name__ == "__main__":
    main()
