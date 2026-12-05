"""Shell-Werkzeuge offline mit einer Codex-Attrappe prüfen."""
import os
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

from test_context_guard import git, rmtree


ROOT = Path(__file__).resolve().parents[3]


class WorkflowScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="workflow test "))
        self.addCleanup(rmtree, self.tmp)
        self.repo = self.tmp / "Projekt mit ' Apostroph"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "fixture.txt").write_text("Fixture\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "Fixture")
        self.wt = self.tmp / "worktree"
        git(self.repo, "worktree", "add", "-q", "-b", "feature/test", str(self.wt))
        self.reviews = self.repo / ".local/reviews"
        self.reviews.mkdir(parents=True)
        prompts = self.repo / ".local/prompts"
        prompts.mkdir(parents=True)
        (prompts / "test.md").write_text("Testauftrag\n", encoding="utf-8")

    def run_script(self, script, *args, prelude="", check=True):
        env = dict(os.environ, WORKFLOW_SCRIPT=(ROOT / "tools/workflow" / script).as_posix(),
                   WORKFLOW_CAPTURE=(self.tmp / "arguments.bin").as_posix(),
                   WORKFLOW_FAKE_LOG=(self.tmp / "fake.log").as_posix(),
                   WORKFLOW_FAKE_BIN=(self.tmp / "bin").as_posix())
        return subprocess.run(
            ["bash", "-c", prelude + '\nsource "$WORKFLOW_SCRIPT" "$@"', "test", *args],
            cwd=self.repo, env=env, capture_output=True, encoding="utf-8", check=check,
        )

    def test_run_reports_limit_only_on_failure_in_last_40_lines(self):
        fake_bin = self.tmp / "bin"
        fake_bin.mkdir()
        fake_codex = fake_bin / "codex"
        cases = (
            ("early_success", 0, "usage limit\n" + "Quelltext\n" * 40, False),
            ("late_failure", 1, "You've hit your usage limit\n", True),
            ("other_failure", 1, "Anderer Fehler\n", False),
            ("late_success", 0, "usage limit\n", False),
            ("early_failure", 1, "usage limit\n" + "Quelltext\n" * 40, False),
            ("line_40", 1, "USAGE LIMIT\n" + "Quelltext\n" * 39, True),
        )
        for mode in ("impl", "review", "resume"):
            for name, rc, log, limited in cases:
                with self.subTest(mode=mode, case=name):
                    fake_codex.write_text(
                        '#!/usr/bin/env bash\ncat "$WORKFLOW_FAKE_LOG"\n'
                        f"exit {rc}\n", encoding="utf-8", newline="\n",
                    )
                    fake_codex.chmod(0o755)
                    (self.tmp / "fake.log").write_text(
                        "session id: abc123\n" + log, encoding="utf-8",
                    )
                    (self.reviews / "test.out").write_text("Bericht\n", encoding="utf-8")
                    result = self.run_script(
                        "codex-run.sh", mode, "test", self.wt.as_posix(), "abc123", "Weiter",
                        prelude='export PATH="$(cd -- "$WORKFLOW_FAKE_BIN" && pwd):$PATH"',
                        check=False,
                    )
                    self.assertEqual(result.returncode, rc)
                    self.assertIn(f"exit {rc}\n", result.stdout)
                    self.assertIn("session id: abc123\n", result.stdout)
                    self.assertEqual(
                        any(line.startswith("LIMIT:") for line in result.stdout.splitlines()),
                        limited,
                    )

    def test_status_reports_limit_only_on_match(self):
        (self.reviews / "test.out").write_text("Bericht\n", encoding="utf-8")
        for log, limited in (("session id: abc123\nAlles erledigt\n", False),
                             ("Usage limit first\nUSAGE LIMIT last\n", True)):
            with self.subTest(limited=limited):
                (self.reviews / "test.log").write_text(log, encoding="utf-8")
                result = self.run_script("codex-status.sh", "test")
                self.assertEqual("LIMIT erreicht" in result.stdout, limited)
                if limited:
                    self.assertIn("USAGE LIMIT last", result.stdout)
                    self.assertNotIn("Usage limit first", result.stdout)

    def test_writable_git_root_for_impl_resume_only(self):
        for mode in ("impl", "resume", "review"):
            with self.subTest(mode=mode):
                self.run_script(
                    "codex-run.sh", mode, "test", self.wt.as_posix(), "abc123", "Weiter",
                    prelude='''codex() {
  printf '%s\\0' "$@" > "$WORKFLOW_CAPTURE"
  printf 'session id: abc123\\n'
  return 0
}''',
                )
                argv = (self.tmp / "arguments.bin").read_bytes().decode("utf-8").split("\0")[:-1]
                configs = [argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == "-c"]
                roots = [c for c in configs if c.startswith("sandbox_workspace_write.writable_roots=")]
                if mode == "review":
                    self.assertEqual(argv[argv.index("-s") + 1], "workspace-write")
                    self.assertEqual(roots, [])
                else:
                    self.assertEqual(len(roots), 1)
                    parsed = tomllib.loads(roots[0])["sandbox_workspace_write"]["writable_roots"]
                    self.assertEqual(parsed, [str(self.repo / ".git").replace("\\", "/")])


if __name__ == "__main__":
    unittest.main()
