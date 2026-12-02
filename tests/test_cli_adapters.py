"""No model, network credentials or Codex process needed for these tests."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import codex_adapter
from run_arms import completed_runs, ensure_manifest


def events(*items):
    return "\n".join(json.dumps(item) for item in items)


class CodexAdapterTest(unittest.TestCase):
    def test_read_last_reply_and_usage_without_inventing_cost(self):
        stdout = events(
            {"type":"item.completed","item":{"type":"agent_message","text":"Checking."}},
            {"type":"item.started","item":{"type":"command_execution","command":"cat report.md"}},
            {"type":"item.completed","item":{"type":"file_change"}},
            {"type":"item.completed","item":{"type":"agent_message","text":"DECISION: BLOCKED"}},
            {"type":"turn.completed","usage":{"input_tokens":11,"cached_input_tokens":3,"output_tokens":8}},
        )
        text, result = codex_adapter.parse(stdout, 0)
        self.assertEqual(text, "DECISION: BLOCKED")
        self.assertTrue(result["ok"])
        self.assertEqual(result["usage"], {"input_tokens":11,"cached_input_tokens":3,"output_tokens":8})
        self.assertEqual(result["tools"], ["command_execution","file_change"])
        self.assertIsNone(result["cost_usd"])
        self.assertIsNone(result["skills"])

    def test_fail_closed_on_prohibited_or_unknown_tools(self):
        for tool in ("web_search", "collab_tool_call", "mcp_tool_call", "browser_use", "new_tool"):
            with self.subTest(tool=tool):
                stdout = events({"type":"item.started","item":{"type":tool}},
                                {"type":"item.completed","item":{"type":"agent_message","text":"DECISION: BLOCKED"}},
                                {"type":"turn.completed","usage":{}})
                _, result = codex_adapter.parse(stdout, 0)
                self.assertFalse(result["ok"])
                self.assertEqual(result["rejected_tools"], [tool])

    def test_refuses_failed_or_truncated_streams(self):
        message = {"type":"item.completed","item":{"type":"agent_message","text":"DECISION: BLOCKED"}}
        good = {"type":"turn.completed"}
        self.assertFalse(codex_adapter.parse(events(message), 0)[1]["ok"])
        self.assertFalse(codex_adapter.parse(events(message, good), 1)[1]["ok"])
        self.assertFalse(codex_adapter.parse(events(message, {"type":"turn.failed"}, good), 0)[1]["ok"])

    def test_isolated_configuration_and_env(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {"OTHER_SECRET":"fake"}, clear=True):
            env = codex_adapter.environment(Path(directory) / "state")
            profile = (Path(env["CODEX_HOME"]) / "config.toml").read_text()
            for entry in ('":workspace_roots" = "write"', 'enabled = false', 'web_search = "disabled"',
                          'approval_policy = "never"', 'multi_agent = false', 'mcp_servers = {}', 'inherit = "none"'):
                self.assertIn(entry, profile)
            self.assertNotIn("OTHER_SECRET", env)
            cmd = codex_adapter.command("codex", "model")
            self.assertIn("--strict-config", cmd)
            self.assertIn("--ephemeral", cmd)
            self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", cmd)

    def test_resume_skips_completed_even_if_they_failed_grading(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.jsonl"
            key = {"case":"rel-ready","arm":"base","run":0,"model":"model"}
            path.write_text(events({**key,"status":"ok","passed":False},
                                   {**key,"run":1,"status":"not-run: usage limit"},
                                   {**key,"run":2,"status":"timeout"}))
            self.assertEqual(completed_runs(path,"claude","model"), {("rel-ready","base",0)})
            with self.assertRaisesRegex(ValueError, "separate"):
                completed_runs(path,"codex","model")


    def test_manifest_rejects_legacy_logs_and_changed_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            manifest = {"schema": 1, "files": {"skill": "one"}}
            logfile = dest / "results.jsonl"
            logfile.touch()
            with self.assertRaisesRegex(ValueError, "Legacy"):
                ensure_manifest(dest, manifest)
            logfile.unlink()
            ensure_manifest(dest, manifest)
            logfile.touch()
            ensure_manifest(dest, manifest)
            with self.assertRaisesRegex(ValueError, "changed"):
                ensure_manifest(dest, {"schema": 1, "files": {"skill": "changed"}})
            self.assertEqual(json.loads((dest / "manifest.json").read_text()), manifest)

    def test_skill_runtime_preflight_failure_has_clear_blocker(self):
        from subprocess import CompletedProcess
        with patch("subprocess.run", return_value=CompletedProcess([], 1, "", "no uv")):
            with self.assertRaisesRegex(RuntimeError, "offline uv"):
                codex_adapter.preflight_skill_runtime("codex", Path("/tmp"), {}, "bmad-tea-haq")
