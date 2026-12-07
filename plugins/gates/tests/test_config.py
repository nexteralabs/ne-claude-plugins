import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gates.config import Config, ConfigError, load_config, parse_config, project_at
from gates.rules import ALL_RULES

from tests.support import TEST_RULES, declare_rules, git, run_gate

# (label, gates.json content, a word the error must name)
BAD_RULES: list[tuple[str, object, str]] = [
    ("not an object", ["main"], "object"),
    ("an unknown key", {"protected_brnch": "main"}, "protected_brnch"),
    ("a flag that is a string", {"forbid_attribution": "yes"}, "forbid_attribution"),
    ("a limit of zero", {"max_file_kb": 0}, "max_file_kb"),
    ("an empty list", {"commit_types": []}, "commit_types"),
    ("a check without a command", {"push_checks": [{"label": "x"}]}, "run"),
    (
        "a check with a bad fallback",
        {"push_checks": [{"label": "x", "run": ["true"], "if_service_down": "ignore"}]},
        "if_service_down",
    ),
    ("fresh_base without a branch", {"fresh_base": True}, "protected_branch"),
]


class Rules(unittest.TestCase):
    def test_bad_rules_say_what_is_wrong(self) -> None:
        for label, raw, named in BAD_RULES:
            with self.subTest(label), self.assertRaises(ConfigError) as caught:
                parse_config(raw)
            self.assertIn(named, str(caught.exception))

    def test_nothing_declared_means_every_rule_off(self) -> None:
        self.assertEqual(parse_config({}), Config())

    def test_every_key_has_its_explanation(self) -> None:
        explained = {rule.key for rule in ALL_RULES}
        settings = {"conventions", "protected_branch"}
        self.assertEqual(set(Config._fields) - explained - settings, set())


class Repositories(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name).resolve()
        git(None, "init", "-q", str(self.repo))

    def test_a_repository_without_the_file_declares_nothing(self) -> None:
        self.assertIsNone(project_at(self.repo))
        self.assertIsNone(load_config(self.repo))

    def test_a_subdirectory_belongs_to_its_repository(self) -> None:
        declare_rules(self.repo)
        (self.repo / "sub").mkdir()
        project = project_at(self.repo / "sub")
        self.assertEqual(project.root if project else None, self.repo)

    def test_a_file_that_is_not_json_is_named(self) -> None:
        path = self.repo / "broken.json"
        path.write_text("{ not json")
        isolated = mock.patch.dict(os.environ, {"GATES_CONFIG": str(path)})
        with isolated, self.assertRaises(ConfigError) as caught:
            load_config(self.repo)
        self.assertIn(str(path), str(caught.exception))

    def test_a_git_hook_refuses_on_unreadable_rules(self) -> None:
        declare_rules(self.repo, {**TEST_RULES, "max_file_kbs": 1})
        result = run_gate("staged-content", cwd=self.repo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("max_file_kbs", result.stderr)

    def test_rules_lists_what_is_on(self) -> None:
        self.assertIn("nothing is checked", run_gate("rules", cwd=self.repo).stdout)
        declare_rules(self.repo, {"max_file_kb": 512})
        listing = run_gate("rules", cwd=self.repo).stdout
        self.assertIn("[on]  max_file_kb", listing)
        self.assertIn("[off] protected_branch", listing)
        self.assertIn("ALLOW_LARGE_FILE=1", listing)


class PersonalFile(unittest.TestCase):
    """The rules live in each person's own file, one section per repository."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.repo = self.home / "app"
        git(None, "init", "-q", str(self.repo))
        self.file = self.home / "gates.json"
        patcher = mock.patch.dict(
            os.environ, {"GATES_CONFIG": str(self.file), "HOME": str(self.home)}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, repositories: object) -> None:
        self.file.write_text(json.dumps({"repositories": repositories}))

    def test_no_file_checks_nothing(self) -> None:
        self.assertIsNone(project_at(self.repo))

    def test_a_section_applies_to_its_repository_only(self) -> None:
        other = self.home / "other"
        git(None, "init", "-q", str(other))
        self.write({str(self.repo): {"protected_branch": "main"}})
        project = project_at(self.repo)
        self.assertEqual(project.config.protected_branch if project else None, "main")
        self.assertIsNone(project_at(other))

    def test_a_path_under_home_can_start_with_a_tilde(self) -> None:
        self.write({"~/app": {"protected_branch": "main"}})
        self.assertIsNotNone(project_at(self.repo))

    def test_a_relative_path_is_refused(self) -> None:
        self.write({"app": {"protected_branch": "main"}})
        with self.assertRaises(ConfigError) as caught:
            project_at(self.repo)
        self.assertIn("absolute", str(caught.exception))

    def test_a_file_without_the_repositories_object_is_refused(self) -> None:
        self.file.write_text(json.dumps({str(self.repo): {}}))
        with self.assertRaises(ConfigError) as caught:
            project_at(self.repo)
        self.assertIn(str(self.file), str(caught.exception))

    def test_a_broken_section_refuses_only_where_it_applies(self) -> None:
        other = self.home / "other"
        git(None, "init", "-q", str(other))
        self.write({str(self.repo): {"max_file_kbs": 1}, str(other): {"protected_branch": "main"}})
        with self.assertRaises(ConfigError) as caught:
            project_at(self.repo)
        self.assertIn("max_file_kbs", str(caught.exception))
        self.assertIsNotNone(project_at(other))

    def test_a_linked_worktree_follows_its_main_checkout(self) -> None:
        (self.repo / "first").write_text("first")
        git(self.repo, "add", "first")
        git(self.repo, "commit", "-q", "-m", "init")
        worktree = self.home / "elsewhere"
        git(self.repo, "worktree", "add", "-q", "-b", "feat/x", str(worktree))
        self.write({str(self.repo): {"protected_branch": "main"}})
        project = project_at(worktree)
        self.assertEqual(project.root if project else None, worktree)

    def test_state_lives_beside_the_file_not_in_the_repository(self) -> None:
        self.write({str(self.repo): {"protected_branch": "main"}})
        project = project_at(self.repo)
        self.assertIsNotNone(project)
        self.assertTrue(project.state.is_relative_to(self.home / "gates" / "state"))
        self.assertFalse(project.state.is_relative_to(self.repo))
