"""Build a throwaway Git repository from the scheduling app. Deterministic commits, synthetic data only."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "skills/bmod-haq/scripts"))
from defects import DEFECTS  # noqa: E402


class Repo:
    def __init__(self, path):
        self.path = Path(path)
        shutil.copytree(HERE / "scheduling-app", self.path, ignore=shutil.ignore_patterns("reports", "__pycache__", "_bmad-output"))
        self.git("init", "-q", "-b", "main")
        self.base = self.commit("Baseline scheduling service")

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_DATE="2026-01-05T10:00:00Z", GIT_COMMITTER_DATE="2026-01-05T10:00:00Z")
        for who in ("AUTHOR", "COMMITTER"):
            env.update({f"GIT_{who}_NAME": "Synthetic", f"GIT_{who}_EMAIL": "synthetic@example.invalid"})
        return subprocess.run(["git", "-C", str(self.path), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def edit(self, name, message):
        for file, old, new in DEFECTS[name]:
            target = self.path / file
            if old is None:
                target.write_text(new)
                continue
            text = target.read_text()
            assert old in text, f"{name}: anchor missing in {file}"
            target.write_text(text.replace(old, new, 1))
        return self.commit(message)

    def write(self, file, text):
        target = self.path / file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text if isinstance(text, str) else json.dumps(text, indent=2))

    def run_tests(self):
        return subprocess.run([sys.executable, "run_tests.py"], cwd=self.path, capture_output=True, text=True).returncode

    def status(self, name, commit, status="passed"):
        self.write(f"reports/{name}.json", {"check": name, "status": status, "commit": commit, "note": "synthetic"})

    def evidence(self, commit):
        self.run_tests()
        self.status("security", commit)
        self.status("performance", commit)

    def risk(self, commit, stage="general-availability", state="accepted"):
        """A reviewed risk assessment, standing in for the human step."""
        import haq
        import hashlib
        source = self.path / "docs/requirements.md"
        data = haq.template("risk-assessment", self.path)
        data.update(artifact_id=f"haq-risk-{stage}", title="Scheduling risk", release_stage=stage, outcome="COMPLETE",
                    created_at="2026-01-05T11:00:00Z",
                    sources=[{"id": "S1", "kind": "requirement", "ref": "docs/requirements.md", "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}],
                    evidence=[{"id": "E1", "source_id": "S1", "locator": "R2", "kind": "document", "observation": "Clients see only their own appointments"}],
                    confirmed_findings=[], suspected_findings=[], assumptions=[], unknowns=[], recommendations=[], next_actions=[],
                    required_reviewer="Quality owner",
                    validation_status={"state": state, "reviewed_by": "Quality owner (synthetic)", "reviewed_at": "2026-01-05T12:00:00Z", "note": None})
        data["details"] = {"risks": [{"id": "RK1", "category": "security", "failure_path": "A client reads another client's appointment", "credible": True,
                                      "consequence": "severe", "likelihood": "possible", "detectability": "hard", "reversibility": "irreversible",
                                      "exposure": "all-customers" if stage != "prototype" else "none", "uncertainty": "Access paths outside service.py are not known", "dependencies": ["permissions.py"],
                                      "validation_depth": "intensive", "validation_activities": ["Negative permission tests"], "source": "new"}],
                           "overall_depth": "intensive", "stage_rationale": "Synthetic", "safeguards": [], "rollout_limits": [], "monitoring": [], "escalation": []}
        path = f"_bmad-output/haq/haq-risk-{stage}/artifact.json"
        self.write(path, data)
        return path

    def manifest(self, candidate, stage="general-availability", expected=None, **extra):
        return {"candidate": candidate, "base": self.base, "release_stage": stage, "expected_commits": expected or [candidate],
                "open_defects": [], "limitations": [], "rollback_plan": "docs/rollback.md", "monitoring_plan": "docs/monitoring.md",
                "risk_assessment": self.risk(candidate, stage), **extra}
