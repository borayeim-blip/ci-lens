import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ci_lens.analyzer import analyze, job_report
from ci_lens.cli import render

class RulesTest(unittest.TestCase):
    def test_evidence_and_order(self):
        r = analyze(["npm error code ERESOLVE", "Process completed with exit code 1"])
        self.assertEqual([f["code"] for f in r["findings"]], ["dependency-conflict", "exit"])
        self.assertEqual(r["findings"][0]["lines"], [1])

    def test_all_known_rules(self):
        cases = {
            "runner-capacity": "No available runners", "cancelled": "The operation was canceled",
            "dependency-conflict": "ResolutionImpossible", "lockfile": "ERR_PNPM_OUTDATED_LOCKFILE",
            "python-import": "ModuleNotFoundError: spam", "node-import": "Cannot find module foo",
            "command-missing": "bash: vite: command not found", "permission": "HTTP 403",
            "disk": "No space left on device", "memory": "heap out of memory",
            "network": "ECONNRESET", "test": "AssertionError", "syntax": "SyntaxError: invalid syntax",
            "timeout": "the action has timed out", "workflow": "Invalid workflow file",
            "exit": "Process completed with exit code 2",
        }
        for code, line in cases.items():
            with self.subTest(code=code):
                self.assertIn(code, [f["code"] for f in analyze([line])["findings"]])

    def test_no_success_claim(self):
        r = analyze(["Process completed with exit code 0", "0 failed"])
        self.assertEqual(r["findings"], [])
        self.assertIn("not evidence of a successful run", render(r, "text"))

    def test_no_secret_or_path_leaks(self):
        secret = "SUPER_SECRET_abc123_ghp_example"
        r = analyze([f"npm error code ERESOLVE TOKEN={secret}", f"Error: {secret}"])
        for fmt in ("text", "markdown", "json"):
            self.assertNotIn(secret, render(r, fmt))

    def test_truncated(self):
        self.assertIn("20 MiB", render(analyze(["line"], True), "markdown"))

    def test_limit_line_locations(self):
        result = analyze(["ModuleNotFoundError: x"] * 25)["findings"][0]
        self.assertEqual(result["count"], 25)
        self.assertEqual(result["lines"], list(range(1, 9)))

    def test_timestamp_and_ansi(self):
        r = analyze(["2027-01-01T12:00:00.000Z \x1b[31mFAIL: test_one\x1b[0m"])
        self.assertEqual(r["findings"][0]["code"], "test")

    def test_job_results(self):
        r = job_report([{"name":"secret", "conclusion":"success"},
            {"name":"secret","conclusion":"cancelled","steps":[]},
            {"status":"queued"}, {"conclusion":"failure","steps":[{}]}])
        self.assertEqual(r["counts"], {"success":1,"cancelled":1,"pending":1,"failure":1})
        self.assertIn("no test result", r["jobs"][1]["observation"])
        self.assertNotIn("secret", render(r, "markdown"))

    def test_unknown_steps_not_claimed(self):
        r = job_report([{"conclusion":"cancelled"}])
        self.assertIsNone(r["jobs"][0]["recorded_steps"])
        self.assertNotIn("before any recorded", r["jobs"][0]["observation"])

class CLITest(unittest.TestCase):
    def cli(self, *args, input=None):
        return subprocess.run([sys.executable,"-m","ci_lens",*args],
                              input=input, capture_output=True, text=True)

    def test_stdin_json(self):
        r = self.cli("analyze","-","--format","json",input="Permission denied")
        self.assertEqual(r.returncode,0)
        self.assertEqual(json.loads(r.stdout)["findings"][0]["code"],"permission")

    def test_fail_on_known(self):
        self.assertEqual(self.cli("analyze","-","--fail-on-findings",input="SyntaxError: bad").returncode,1)
        self.assertEqual(self.cli("analyze","-","--fail-on-findings",input="OK").returncode,0)

    def test_never_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "report.md"
            p.write_text("KEEP", encoding="utf-8")
            result = self.cli("analyze","-","--output",str(p),input="Error")
            self.assertEqual(result.returncode,2)
            self.assertEqual(p.read_text(), "KEEP")

    def test_job_format_error(self):
        self.assertEqual(self.cli("jobs","-",input='{"jobs":[3]}').returncode,2)

    def test_action_runner(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as d:
            summary = Path(d) / "summary.md"
            summary.write_text("Existing summary\n", encoding="utf-8")
            env = dict(os.environ, CI_LENS_LOG_FILE=str(root / "examples/npm-failure.txt"),
                       GITHUB_STEP_SUMMARY=str(summary))
            result = subprocess.run([sys.executable, str(root / "action_runner.py")],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            text = summary.read_text()
            self.assertIn("Existing summary", text)
            self.assertIn("Dependency resolution conflict", text)
            self.assertNotIn("npm error code", text)

    def test_version(self):
        self.assertIn("0.1.0", self.cli("--version").stdout)

if __name__ == "__main__":
    unittest.main()
