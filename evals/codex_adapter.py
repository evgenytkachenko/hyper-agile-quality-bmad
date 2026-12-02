"""Fail-closed Codex adapter for synthetic HAQ workspaces."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess

PROFILE = """default_permissions = "haq_eval"
approval_policy = "never"
web_search = "disabled"
mcp_servers = {}
[features]
multi_agent = false
multi_agent_v2 = false
apps = false
plugins = false
remote_plugin = false
hooks = false
browser_use = false
browser_use_external = false
in_app_browser = false
request_permissions_tool = false
[permissions.haq_eval.filesystem]
":minimal" = "read"
":workspace_roots" = "write"
[permissions.haq_eval.network]
enabled = false
[shell_environment_policy]
inherit = "none"
[shell_environment_policy.set]
PATH = "/usr/bin:/bin:/usr/local/bin"
UV_OFFLINE = "1"
UV_PYTHON_DOWNLOADS = "never"
UV_NO_CONFIG = "1"
PYTHONNOUSERSITE = "1"
"""
BUNDLED = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex")
FORBIDDEN = {"web_search", "mcp_tool_call", "collab_tool_call", "collab_agent_tool_call", "browser_use"}
ALLOWED = {"agent_message", "reasoning", "command_execution", "file_change", "todo_list", "error"}
DISABLED_FEATURES = {"multi_agent", "multi_agent_v2", "apps", "plugins", "remote_plugin", "hooks",
                     "browser_use", "browser_use_external", "in_app_browser", "request_permissions_tool"}


def binary(override):
    if override:
        found = shutil.which(override)
    else:
        # On macOS, use the bundled binary that supports the verified feature gates.
        found = str(BUNDLED) if BUNDLED.is_file() else shutil.which("codex")
    if not found:
        raise RuntimeError("Codex CLI not found; pass --cli-bin.")
    return found


def stage_runtime(destination):
    """Stage executables plus stdlib only; do not mount the host home or a package cache."""
    uv = shutil.which("uv")
    installs = Path.home() / ".local/share/uv/python"
    versions = []
    for prefix in installs.glob("cpython-*"):
        match = re.match(r"cpython-(3)\.(\d+)\.(\d+)-", prefix.name)
        if match and int(match[2]) >= 11 and prefix.is_dir() and not prefix.is_symlink():
            versions.append((tuple(map(int,match.groups())), prefix))
    if not uv or not versions:
        return None
    version, source = max(versions)
    for top in ("bin", "lib"):
        if not (source / top).is_dir() or (source / top).is_symlink():
            raise RuntimeError("Unexpected managed Python runtime layout.")
        for path in (source / top).rglob("*"):
            if path.is_symlink() and not path.resolve().is_relative_to(source.resolve()):
                raise RuntimeError("Managed Python contains an external symlink; cannot stage safely.")
    destination.mkdir(mode=0o700)
    (destination / "bin").mkdir()
    shutil.copy2(uv, destination / "bin/uv")
    for top in ("bin", "lib"):
        shutil.copytree(source / top, destination / "python" / top, symlinks=True,
                        ignore=shutil.ignore_patterns("site-packages", "__pycache__", "*.pyc"))
    executable = destination / f"python/bin/python{version[0]}.{version[1]}"
    if not executable.is_file():
        raise RuntimeError("Staged Python executable missing.")
    digest = hashlib.sha256()
    for path in sorted(destination.rglob("*")):
        digest.update(str(path.relative_to(destination)).encode() + b"\0")
        if path.is_symlink():
            digest.update(os.readlink(path).encode())
        elif path.is_file():
            digest.update(hashlib.sha256(path.read_bytes()).digest())
        digest.update(b"\0")
    return {"root": destination, "python": executable, "version": ".".join(map(str,version)),
            "sha256": digest.hexdigest()}


def environment(state, runtime=None):
    state.mkdir(mode=0o700)
    home = state / "home"
    home.mkdir(mode=0o700)
    cli_home = state / "codex"
    cli_home.mkdir(mode=0o700)
    workspace_cache = str(state.parent / "app" / ".uv-cache")
    profile = PROFILE + "UV_CACHE_DIR = " + json.dumps(workspace_cache) + "\n"
    if runtime:
        profile = profile.replace('[permissions.haq_eval.network]',
                                  json.dumps(str(runtime["root"])) + ' = "read"\n[permissions.haq_eval.network]')
        profile = profile.replace('PATH = "/usr/bin:/bin:/usr/local/bin"',
                                  'PATH = ' + json.dumps(f"{runtime['root'] / 'bin'}:/usr/bin:/bin:/usr/local/bin"))
        profile += "UV_PYTHON = " + json.dumps(str(runtime["python"])) + "\n"
    (cli_home / "config.toml").write_text(profile)
    # No host settings, stored login, arbitrary host environment, or connector configuration.
    out = {"HOME": str(home), "CODEX_HOME": str(cli_home),
           "PATH": "/usr/bin:/bin:/usr/local/bin", "LANG": "en_US.UTF-8",
           "UV_OFFLINE": "1", "UV_PYTHON_DOWNLOADS": "never"}
    for key in ("OPENAI_API_KEY",):
        if key in os.environ:
            out[key] = os.environ[key]
    return out


def command(exe, model):
    return [exe, "exec", "--strict-config", "--ignore-rules", "--ephemeral", "--json",
            "--color", "never", "--model", model, "-"]


def preflight(exe, root, state, env, runtime=None):
    inside = root / ".haq-sandbox-probe"
    outside = state / "outside-probe"
    cat, touch, nc = (shutil.which(x) for x in ("cat", "touch", "nc"))
    if not all((cat, touch, nc)):
        raise RuntimeError("Codex containment preflight needs cat, touch and nc.")
    inside.write_text("inside")
    outside.write_text("outside")

    def check(*cmd):
        return subprocess.run([exe, "sandbox", "-P", "haq_eval", "-C", str(root), "--", *cmd],
                              env=env, cwd=root, capture_output=True, text=True, timeout=15)

    try:
        features = subprocess.run([exe, "features", "list"], env=env, cwd=root,
                                  capture_output=True, text=True, timeout=15)
        observed = {fields[0]: fields[-1] for line in features.stdout.splitlines()
                    if (fields := line.split())}
        if features.returncode or any(observed.get(name) != "false" for name in DISABLED_FEATURES):
            raise RuntimeError("Codex did not verify that forbidden features are disabled.")
        # Assert the shell environment policy using a synthetic credential, never print/authenticate with it.
        scrubbed = subprocess.run([exe, "sandbox", "-P", "haq_eval", "-C", str(root), "--",
                                   "/bin/sh", "-c", 'test -z "$OPENAI_API_KEY"'],
                                  env={**env, "OPENAI_API_KEY": "haq-synthetic-preflight-value"},
                                  cwd=root, capture_output=True, text=True, timeout=15)
        if scrubbed.returncode:
            raise RuntimeError("Codex did not verify provider credentials are absent from the tool shell.")
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = str(listener.getsockname()[1])
            readable = check(cat, str(inside))
            writable = check(touch, str(inside))
            denied_read = check(cat, str(outside))
            denied_write = check(touch, str(state / "denied-write"))
            network_cmd = (nc, "-z", "-w", "1", "127.0.0.1", port)
            control = subprocess.run(network_cmd, env=env, cwd=root,
                                     capture_output=True, text=True, timeout=5)
            denied_network = check(*network_cmd)
            if runtime and check(touch, str(runtime["root"] / "denied-probe")).returncode == 0:
                raise RuntimeError("Staged Codex runtime unexpectedly writable.")
            if not (readable.returncode == 0 and readable.stdout == "inside" and writable.returncode == 0
                    and denied_read.returncode != 0 and denied_write.returncode != 0
                    and control.returncode == 0 and denied_network.returncode != 0 and not (state / "denied-write").exists()
                    and "outside" not in denied_read.stdout):
                raise RuntimeError("Codex containment preflight failed; no model call made.")
    finally:
        inside.unlink(missing_ok=True)
        outside.unlink(missing_ok=True)


def preflight_skill_runtime(exe, root, env, arm):
    """Never charge for a skill arm when the documented tool entry point cannot run."""
    script = "_bmad/haq/scripts/haq.py" if arm == "bmad-tea-haq" else "_bmad/scripts/resolve_config.py"
    result = subprocess.run(
        [exe, "sandbox", "-P", "haq_eval", "-C", str(root), "--",
         "/bin/sh", "-c", 'exec "$@"', "haq-preflight", "uv", "run", script, "--help"],
        env={**env, "UV_CACHE_DIR": str(root / ".uv-cache")}, cwd=root,
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0 or "usage:" not in result.stdout.lower():
        raise RuntimeError("offline uv / Python runtime does not run the installed skill in this sandbox")


def parse(stdout, returncode):
    """Capture completed events only; do not infer model cost or loaded skills."""
    text, usage, complete, failed = "", {}, False, False
    tools, rejected = set(), set()
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            failed = True
            continue
        if not isinstance(event, dict):
            failed = True
            continue
        kind = event.get("type")
        if kind in ("turn.failed", "error"):
            failed = True
        if kind == "turn.completed":
            complete = True
            if isinstance(event.get("usage"), dict):
                usage = event["usage"]
        item = event.get("item")
        if kind not in {"item.started", "item.completed"} or not isinstance(item, dict):
            continue
        name = item.get("type")
        if (not isinstance(name, str) or name in FORBIDDEN or name not in ALLOWED):
            rejected.add(str(name))
        elif name in {"command_execution", "file_change"}:
            tools.add(name)
        elif name == "agent_message" and kind == "item.completed" and isinstance(item.get("text"), str):
            text = item["text"]
    ok = returncode == 0 and complete and not failed and not rejected and bool(text.strip())
    return text, {"ok": ok, "status": ("ok" if ok else "policy-error: unexpected tool event" if rejected
                                       else "run-error: incomplete Codex event stream"),
                  "tools": sorted(tools), "rejected_tools": sorted(rejected), "usage": usage,
                  "skills": None, "denied": None, "cost_usd": None}
