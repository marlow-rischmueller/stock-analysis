"""Projektvorgaben für Workflow-Dokumentation und Git-Zeilenenden."""
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


class ProjectWorkflowTests(unittest.TestCase):
    def test_control_file_references_match_project(self):
        for rel in (".claude/hooks/context_guard.py", ".claude/hooks/session_handoff.py",
                    ".claude/skills/handoff/SKILL.md", ".claude/hooks/README.md"):
            with self.subTest(file=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                for name in ("docs/HANDOFF.md", "docs/PLAN.md", "docs/STATUS.md",
                             "docs/08_Entscheidungen.md", "CLAUDE.md", "AGENTS.md"):
                    self.assertIn(name, text)
                self.assertNotIn("DECISIONS.md", text)
                self.assertNotIn("TASKS.md", text)

    def test_readme_marks_previous_project_measurements(self):
        text = (ROOT / ".claude/hooks/README.md").read_text(encoding="utf-8")
        self.assertIn("im Vorprojekt gemessen", text)
        for obsolete in ("E-35", "E-36", "Dell", "21 Worktrees"):
            self.assertNotIn(obsolete, text)

    def test_git_line_endings_and_shell_checkout(self):
        result = subprocess.run(
            ["git", "check-attr", "text", "eol", "--", "probe.sh", "probe.ps1", "probe.txt"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        self.assertEqual(result.stdout.splitlines(), [
            "probe.sh: text: set", "probe.sh: eol: lf",
            "probe.ps1: text: set", "probe.ps1: eol: crlf",
            "probe.txt: text: auto", "probe.txt: eol: unspecified",
        ])
        scripts = list((ROOT / "tools/workflow").glob("*.sh"))
        self.assertTrue(scripts)
        for script in scripts:
            with self.subTest(file=script.name):
                self.assertNotIn(b"\r", script.read_bytes())


if __name__ == "__main__":
    unittest.main()
