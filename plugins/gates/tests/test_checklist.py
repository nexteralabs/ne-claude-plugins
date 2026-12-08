import unittest
from pathlib import Path

from tests.support import TEST_RULES, declare_rules, git, ruled_repository, run_gate

CHECKLIST_RULES = {
    **TEST_RULES,
    "checklist": [{"name": "review", "description": "Review run on the branch"}],
}


class ChecklistInit(unittest.TestCase):
    """The checklist lives in the personal state directory, outside the repository."""

    def setUp(self) -> None:
        self.root = ruled_repository(self)
        declare_rules(self.root, CHECKLIST_RULES)
        git(self.root, "switch", "-q", "-c", "feat/x")
        git(self.root, "commit", "-q", "--allow-empty", "-m", "chore: start")

    def created_path(self, stdout: str) -> Path:
        return Path(stdout.strip().removeprefix("Created ").removeprefix("Already there: "))

    def test_init_creates_the_checklist_and_says_where(self) -> None:
        result = run_gate("checklist", "init", cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("Created "), result.stdout)
        path = self.created_path(result.stdout)
        self.assertTrue(path.is_file(), path)
        self.assertNotIn(self.root, path.parents)
        self.assertIn("review", path.read_text())

    def test_a_second_init_keeps_the_checklist_and_says_where(self) -> None:
        first = self.created_path(run_gate("checklist", "init", cwd=self.root).stdout)
        result = run_gate("checklist", "init", cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("Already there: "), result.stdout)
        self.assertEqual(self.created_path(result.stdout), first)
