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

    def _capture_codex(self, mode, env_prelude="", sid="abc123", header=""):
        self.run_script(
            "codex-run.sh", mode, "test", self.wt.as_posix(), sid, "Weiter",
            prelude=env_prelude + '''
codex() {
  printf '%s\\0' "$@" > "$WORKFLOW_CAPTURE"
  printf 'model: gpt-test\\nreasoning effort: low\\nsession id: ''' + sid + '''\\n'
  return 0
}''',
        )
        return (self.tmp / "arguments.bin").read_bytes().decode("utf-8").split("\0")[:-1]

    @staticmethod
    def _effort(argv):
        configs = [argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == "-c"]
        return [c for c in configs if c.startswith("model_reasoning_effort=")]

    def test_default_model_is_current_sol_for_new_runs(self):
        for mode in ("impl", "review"):
            with self.subTest(mode=mode):
                argv = self._capture_codex(mode, "unset CODEX_MODEL CODEX_EFFORT")
                self.assertEqual(argv[argv.index("-m") + 1], "gpt-6.2-sol")
                self.assertEqual(self._effort(argv), ["model_reasoning_effort=medium"])

    def test_explicit_model_and_effort_override_defaults(self):
        argv = self._capture_codex("impl", "export CODEX_MODEL=gpt-6-luna CODEX_EFFORT=low")
        self.assertEqual(argv[argv.index("-m") + 1], "gpt-6-luna")
        self.assertEqual(self._effort(argv), ["model_reasoning_effort=low"])

    def test_resume_keeps_original_configuration_from_run_log(self):
        self._capture_codex("impl", "export CODEX_MODEL=gpt-6.1-terra CODEX_EFFORT=high", sid="s-1")
        argv = self._capture_codex("resume", "unset CODEX_MODEL CODEX_EFFORT", sid="s-1")
        self.assertEqual(argv[:3], ["exec", "resume", "s-1"])
        self.assertEqual(argv[argv.index("-m") + 1], "gpt-6.1-terra")
        self.assertEqual(self._effort(argv), ["model_reasoning_effort=high"])

    def test_resume_explicit_change_wins_over_original(self):
        self._capture_codex("impl", "export CODEX_MODEL=gpt-6-luna CODEX_EFFORT=medium", sid="s-2")
        argv = self._capture_codex("resume", "export CODEX_MODEL=gpt-6.2-sol CODEX_EFFORT=high", sid="s-2")
        self.assertEqual(argv[argv.index("-m") + 1], "gpt-6.2-sol")
        self.assertEqual(self._effort(argv), ["model_reasoning_effort=high"])

    def test_resume_unknown_session_falls_back_to_old_log_header(self):
        (self.reviews / "alt.log").write_text(
            "model: gpt-6.1-sol\nreasoning effort: high\nsession id: s-alt\n", encoding="utf-8")
        argv = self._capture_codex("resume", "unset CODEX_MODEL CODEX_EFFORT", sid="s-alt")
        self.assertEqual(argv[argv.index("-m") + 1], "gpt-6.1-sol")
        self.assertEqual(self._effort(argv), ["model_reasoning_effort=high"])

    def test_run_log_records_requested_and_reported_configuration(self):
        self._capture_codex("review", "export CODEX_MODEL=gpt-6.2-sol CODEX_EFFORT=high", sid="s-3")
        lines = (self.repo / ".local/metriken/codex-laeufe.tsv").read_text(encoding="utf-8").splitlines()
        fields = lines[-1].split("\t")
        self.assertEqual(fields[1:], ["review", "test", "gpt-6.2-sol", "high", "s-3", "0", "gpt-test", "low"])


if __name__ == "__main__":
    unittest.main()
