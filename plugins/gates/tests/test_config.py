import tempfile
import unittest
from pathlib import Path

from gates.config import Config, ConfigError, load_config, parse_config, project_at
from gates.rules import ALL_RULES

from tests.support import TEST_RULES, declare_rules, git, run_gate

# (label, gates.json content, a word the error must name)
BAD_RULES: list[tuple[str, object, str]] = [
    ("not an object", ["main"], "object"),
    ("an unknown key", {"protected_brnch": "main"}, "protected_brnch"),
    ("a flag that is a string", {"forbid_blind_kill": "yes"}, "forbid_blind_kill"),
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
        settings = {"conventions", "generated", "protected_branch"}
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
        path = declare_rules(self.repo)
        path.write_text("{ not json")
        with self.assertRaises(ConfigError) as caught:
            load_config(self.repo)
        self.assertIn(str(path), str(caught.exception))

    def test_a_git_hook_refuses_on_unreadable_rules(self) -> None:
        declare_rules(self.repo, {**TEST_RULES, "max_file_kbs": 1})
        result = run_gate("staged-content", cwd=self.repo)
        self.assertEqual(result.returncode, 2)
        self.assertIn("max_file_kbs", result.stderr)

    def test_rules_lists_what_is_on(self) -> None:
        self.assertIn("nothing is checked", run_gate("rules", cwd=self.repo).stdout)
        declare_rules(self.repo, {"forbid_blind_kill": True})
        listing = run_gate("rules", cwd=self.repo).stdout
        self.assertIn("[on]  forbid_blind_kill", listing)
        self.assertIn("[off] max_file_kb", listing)
        self.assertIn("ALLOW_BLIND_KILL=1", listing)
