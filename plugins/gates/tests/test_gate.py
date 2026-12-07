import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import PLUGIN_ROOT, clean_env, run_gate

WORKFLOW = PLUGIN_ROOT


def bash_payload(command: object) -> str:
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})


def denial(stdout: str) -> str:
    """The deny reason in a PreToolUse verdict, or an empty string when it allows."""
    if not stdout:
        return ""
    output = json.loads(stdout).get("hookSpecificOutput", {})
    return output.get("permissionDecisionReason", "") if output.get("permissionDecision") else ""


class BrokenGates(unittest.TestCase):
    """A copy of the gates with one module broken, as an over-eager `ruff --fix` once left it."""

    def break_copy(self, module: str, old: str, new: str) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.copy = Path(directory.name) / "workflow"
        ignored = shutil.ignore_patterns("state", "tests", "__pycache__")
        shutil.copytree(WORKFLOW, self.copy, ignore=ignored)
        broken = self.copy / "gates" / module
        source = broken.read_text()
        self.assertIn(old, source)
        broken.write_text(source.replace(old, new, 1))

    def run_copy(self, subcommand: str, stdin: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.copy / "gate.py"), subcommand],
            input=stdin,
            capture_output=True,
            text=True,
            env=clean_env(),
        )

    def break_import(self) -> None:
        self.break_copy("sizes.py", "\ndef size_problems", "\nundefined_name\n\ndef size_problems")

    def test_gates_that_no_longer_import_deny_every_command(self) -> None:
        self.break_import()
        result = self.run_copy("pretooluse", bash_payload("git status"))
        self.assertEqual(result.returncode, 0)
        self.assertIn("NameError", denial(result.stdout))
        self.assertIn("ALLOW_BROKEN_GATE=1", denial(result.stdout))

    def test_shared_code_that_crashes_denies(self) -> None:
        """Every gate goes through it: a crash at run time, not at import."""
        signature = "def separated_commands(command: str) -> list[tuple[str, list[str]]]:\n"
        self.break_copy("shell.py", signature, signature + "    raise OSError('shell broke')\n")
        result = self.run_copy("pretooluse", bash_payload("git switch -c feat/x"))
        self.assertEqual(result.returncode, 0)
        self.assertIn("OSError", denial(result.stdout))

    def test_the_hatch_lets_the_command_through(self) -> None:
        self.break_import()
        for command in ["ALLOW_BROKEN_GATE=1 git status", "cd x && ALLOW_BROKEN_GATE=1 git status"]:
            with self.subTest(command):
                result = self.run_copy("pretooluse", bash_payload(command))
                self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_the_hatch_must_be_in_front_of_a_command(self) -> None:
        self.break_import()
        for command in [
            'git commit -m "docs: ALLOW_BROKEN_GATE=1"',
            "git push; echo ALLOW_BROKEN_GATE=1",
        ]:
            with self.subTest(command):
                result = self.run_copy("pretooluse", bash_payload(command))
                self.assertIn("NameError", denial(result.stdout))

    def test_the_git_hooks_fail_loudly(self) -> None:
        """Outside PreToolUse a non-zero exit already refuses: the traceback is the message."""
        self.break_import()
        result = self.run_copy("pre-push", "")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("NameError", result.stderr)


class OddPayloads(unittest.TestCase):
    def test_a_command_that_is_not_a_string_is_denied(self) -> None:
        for command in [None, 42, ["git", "push"]]:
            with self.subTest(command):
                result = run_gate("pretooluse", stdin=bash_payload(command))
                self.assertEqual(result.returncode, 0)
                self.assertIn("The gates crashed", denial(result.stdout))
