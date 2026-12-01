# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Read-only git facts. Repository content is untrusted: no hooks, external diffs, textconv or pagers run."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

# A path match is a prompt to look, not a finding. Absence of a match says nothing about risk.
SENSITIVE = {
    "permissions": r"auth|permission|role|access|acl|policy|session|login|tenant",
    "data-contract": r"schema|migration|openapi|swagger|\.proto$|graphql|contract",
    "persistence": r"repositor|storage|store|database|\bdb\b|dao|model",
    "delivery": r"\.github/|\.gitlab-ci|jenkinsfile|dockerfile|deploy|terraform|helm",
    "configuration": r"config|settings|\.env|feature.?flag",
    "shared": r"shared|common|utils?/|/lib/|core/",
    "test": r"(^|/)tests?/|test_|_test\.|\.spec\.|\.test\.",
    "dependency": r"requirements.*\.txt$|package(-lock)?\.json$|pyproject\.toml$|go\.(mod|sum)$|pom\.xml$|uv\.lock$",
}


class GitError(Exception):
    pass


def git(root: Path, *args: str, text: bool = True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    command = ["git", "-C", str(root), "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", *args]
    try:
        done = subprocess.run(command, capture_output=True, env=env, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitError(f"git could not run: {error}") from error
    if done.returncode:
        raise GitError(done.stderr.decode("utf-8", "replace").strip() or f"git exited {done.returncode}")
    return done.stdout.decode("utf-8", "replace") if text else done.stdout


def resolve(root: Path, ref: str) -> str:
    return git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}").strip()


def identity(root: Path) -> dict:
    try:
        top = Path(git(root, "rev-parse", "--show-toplevel").strip())
        head = resolve(root, "HEAD")
        # HAQ's own reports must not make the tree they describe look modified.
        dirty = [line for line in git(root, "status", "--porcelain").splitlines() if "_bmad-output" not in line]
        return {"available": True, "identity": top.name, "head_commit": head, "dirty": bool(dirty)}
    except GitError as error:
        return {"available": False, "reason": str(error)}


def changeset(root: Path, base: str, head: str) -> dict:
    base_sha, head_sha = resolve(root, base), resolve(root, head)
    span = f"{base_sha}..{head_sha}"
    commits = []
    for line in git(root, "log", "--format=%H%x1f%s", span).splitlines():
        sha, _, subject = line.partition("\x1f")
        commits.append({"commit": sha, "subject": subject})
    raw = git(root, "diff", "--no-ext-diff", "--no-textconv", "--numstat", "--no-renames", "-z", span)
    files = []
    for row in filter(None, raw.split("\0")):
        added, removed, path = row.split("\t", 2)
        hints = [k for k, pattern in SENSITIVE.items() if re.search(pattern, path, re.I)]
        files.append({"path": path, "added": added, "removed": removed, "hints": hints})
    return {"base_commit": base_sha, "head_commit": head_sha, "commits": commits, "files": files,
            "note": "Hints come from path names only. Size and missing hints are not evidence of low risk."}


def show(root: Path, commit: str, path: str) -> bytes | None:
    try:
        return git(root, "show", "--no-ext-diff", "--no-textconv", f"{commit}:{path}", text=False)
    except GitError:
        return None
