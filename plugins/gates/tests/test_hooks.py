import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gates import push
from gates.config import Check, Config, Project

from tests.support import (
    PLUGIN_ROOT,
    TEST_RULES,
    declare_rules,
    denied,
    feature_branch_clone,
    git,
    refusal,
    run_gate,
)

PASSING = (Check("check", ("true",)),)
FAILING = (Check("check", ("false",)),)
WITH_TYPECHECK = (*PASSING, Check("typecheck", ("false",)))
COMMIT = 'git commit -m "fix(x): y"'


UNREADABLE = ["not json", "[]", '{"tool_input": "git push"}']


class PreToolUse(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name).resolve()
        git(None, "init", "-q", str(self.repo))

    def test_an_unreadable_payload_refuses_where_rules_were_asked_for(self) -> None:
        declare_rules(self.repo)
        for payload in UNREADABLE:
            with self.subTest(payload):
                result = run_gate("pretooluse", stdin=payload, cwd=self.repo)
                self.assertEqual(result.returncode, 0)
                verdict = json.loads(result.stdout)["hookSpecificOutput"]
                self.assertEqual(verdict["permissionDecision"], "deny")
                self.assertIn("disable the gates plugin", verdict["permissionDecisionReason"])

    def test_an_unreadable_payload_passes_where_no_rules_were_asked_for(self) -> None:
        for payload in UNREADABLE:
            with self.subTest(payload):
                result = run_gate("pretooluse", stdin=payload, cwd=self.repo)
                self.assertEqual((result.returncode, result.stdout), (0, ""))


class PluginHooks(unittest.TestCase):
    def test_the_bash_hook_runs_pretooluse(self) -> None:
        declared = json.loads((PLUGIN_ROOT / "hooks" / "hooks.json").read_text())
        (entry,) = declared["hooks"]["PreToolUse"]
        (hook,) = entry["hooks"]
        self.assertEqual(entry["matcher"], "Bash")
        self.assertTrue(
            hook["command"].endswith('"${CLAUDE_PLUGIN_ROOT}/gate.py" pretooluse'), hook["command"]
        )
        self.assertGreater(hook["timeout"], push.CHECKS_BUDGET_SECONDS)


class TargetRepository(unittest.TestCase):
    """Each command is judged by the repository it runs in, not the session's."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.session = feature_branch_clone(self.root)
        self.other = self.session.parent / "other"
        git(None, "init", "-q", "-b", "main", str(self.other))
        (self.other / "first").write_text("first")
        git(self.other, "add", "first")
        git(self.other, "commit", "-q", "-m", "init")

    def test_a_repository_without_rules_is_not_checked(self) -> None:
        for command in [
            f"cd {self.other} && {COMMIT}",
            f'cd {self.other} && git commit -m "Fixed it"',
            f"git -C {self.other} {COMMIT[4:]}",
            f'cd {self.other} && gh pr create --title "Anything" --body "x"',
            f"cd {self.other} && git push",
        ]:
            with self.subTest(command):
                self.assertFalse(denied(command, self.session))

    def test_the_target_repository_rules_apply(self) -> None:
        declare_rules(self.other)
        self.assertIn("You are on `main`", refusal(f"cd {self.other} && {COMMIT}", self.session))

    def test_the_target_branch_is_read_not_the_session_one(self) -> None:
        """The nextera case: session on main, target on a feature branch."""
        declare_rules(self.other)
        git(self.other, "switch", "-q", "-c", "fix/x")
        git(self.session, "switch", "-q", "main")
        self.assertFalse(denied(f"cd {self.other} && {COMMIT}", self.session))
        self.assertTrue(denied(COMMIT, self.session))

    def test_a_relative_cd_is_followed(self) -> None:
        declare_rules(self.other)
        self.assertTrue(denied(f"cd ../other && {COMMIT}", self.session))

    def test_a_cd_that_cannot_be_followed_is_refused(self) -> None:
        for command in [f'cd "$TARGET" && {COMMIT}', f"cd missing; {COMMIT}"]:
            with self.subTest(command):
                self.assertIn("ALLOW_UNKNOWN_DIR=1", refusal(command, self.session))
        hatch = f'cd "$TARGET" && ALLOW_UNKNOWN_DIR=1 {COMMIT}'
        self.assertNotIn("ALLOW_UNKNOWN_DIR", refusal(hatch, self.session))
        for harmless in ['cd "$TARGET" && ls', 'cd "$TARGET" && gh pr view 7']:
            with self.subTest(harmless):
                self.assertFalse(denied(harmless, self.session))

    def test_an_unknown_cd_is_not_refused_where_no_rules_are_declared(self) -> None:
        self.assertFalse(denied(f'cd "$TARGET" && {COMMIT}', self.other))

    def test_a_branch_created_through_bash_after_an_unknown_cd(self) -> None:
        reason = refusal("cd \"$X\" && bash -c 'git switch -c feat/y origin/main'", self.session)
        self.assertIn("cannot follow", reason)

    def test_a_subshell_cd_does_not_hide_the_commit_after_it(self) -> None:
        """Back in the session's repository after `( … )`: its rules apply."""
        git(self.session, "switch", "-q", "main")
        for command in [
            f"(cd {self.other} && ls); {COMMIT}",
            f"pushd {self.other}; popd; {COMMIT}",
        ]:
            with self.subTest(command):
                self.assertIn("You are on `main`", refusal(command, self.session))

    def test_git_dir_and_work_tree_name_the_repository(self) -> None:
        declare_rules(self.other)
        command = f"git --git-dir={self.other}/.git --work-tree={self.other} {COMMIT[4:]}"
        self.assertIn("You are on `main`", refusal(command, self.session))

    def test_unreadable_rules_refuse(self) -> None:
        path = declare_rules(self.other, {**TEST_RULES, "protected_brnch": "main"})
        reason = refusal(f"cd {self.other} && {COMMIT}", self.session)
        self.assertIn("protected_brnch", reason)
        self.assertIn(str(path), reason)

    def test_the_session_payload_cwd_is_the_start(self) -> None:
        declare_rules(self.other)
        payload = json.dumps(
            {"tool_name": "Bash", "tool_input": {"command": COMMIT}, "cwd": str(self.other)}
        )
        self.assertIn("You are on `main`", run_gate("pretooluse", stdin=payload).stdout)


class Push(unittest.TestCase):
    """The push checks with no container: a stack that is up, a receipt in a temp dir."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        git(None, "init", "-q", str(self.root))
        self.stand_in("running_services", lambda _root: {"backend"})
        self.stand_in("tree_fingerprint", lambda _root: "tree-1")
        self.checks(PASSING)

    def stand_in(self, name: str, replacement: object) -> None:
        patcher = mock.patch.object(push, name, replacement)
        patcher.start()
        self.addCleanup(patcher.stop)

    def checks(self, outcome: tuple[Check, ...]) -> None:
        self.project = Project(self.root, Config(push_checks=outcome))
        self.stand_in("project_at", lambda _directory: self.project)

    def refusal(self, command: str) -> str | None:
        return push.push_refusal(command, self.root)

    def pre_push(self) -> int:
        with mock.patch.object(Path, "cwd", return_value=self.root):
            return push.cmd_pre_push([])

    def test_a_push_whose_check_fails_is_refused(self) -> None:
        self.checks(FAILING)
        self.assertIn("`check` failed", self.refusal("git push origin feat/x") or "")

    def test_a_check_that_hangs_is_refused_before_the_hook_times_out(self) -> None:
        self.stand_in("CHECKS_BUDGET_SECONDS", 1)
        self.checks((Check("slow", ("sleep", "5")),))
        self.assertIn("`slow` did not finish", self.refusal("git push") or "")

    def test_a_check_whose_service_is_down(self) -> None:
        self.checks((Check("lint", ("true",), service="frontend"),))
        self.assertIn("`frontend` is not running", self.refusal("git push") or "")
        self.checks(tuple(Check(label, ("true",), service="frontend") for label in "ab"))
        self.assertEqual((self.refusal("git push") or "").count("is not running"), 1)
        self.checks((Check("lint", ("false",), service="frontend", if_service_down="skip"),))
        self.assertIsNone(self.refusal("git push"))

    def test_a_passing_push_spares_the_git_hook(self) -> None:
        self.assertIsNone(self.refusal("git push"))
        self.assertTrue((self.project.state / push.RECEIPT_NAME).exists())
        self.assertFalse((self.root / ".claude").exists(), "nothing written in the repository")

        # The git hook then skips, even with checks that would fail.
        self.checks(FAILING)
        self.assertEqual(self.pre_push(), 0)

    def test_the_git_hook_runs_again_once_the_tree_changed(self) -> None:
        self.refusal("git push")

        self.stand_in("tree_fingerprint", lambda _root: "tree-2")
        self.checks(FAILING)
        self.assertEqual(self.pre_push(), 1)

    def test_the_git_hook_runs_a_check_the_receipt_lacks(self) -> None:
        """Pushed while the frontend was down: the typecheck never ran."""
        self.refusal("git push")

        self.checks(WITH_TYPECHECK)
        self.assertEqual(self.pre_push(), 1)

    def test_no_check_runs(self) -> None:
        self.checks(FAILING)
        for command in ["SKIP_PREPUSH=1 git push", "git status", 'echo "git push"']:
            with self.subTest(command):
                self.assertIsNone(self.refusal(command))
