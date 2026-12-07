"""Helpers shared by the gate tests: running gate.py, and throwaway repositories.

The strings under test are the ones the gate refuses, which is why the cases
are built here rather than typed into a shell: a command line containing them
would trip the very gate it is meant to exercise.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
GATE_SCRIPT = PLUGIN_ROOT / "gate.py"

# Every test, and every gate.py it runs, reads this personal file, never the real one,
# and keeps its state beside it. Removed when the interpreter exits.
_PERSONAL = tempfile.TemporaryDirectory()
os.environ["GATES_CONFIG"] = str(Path(_PERSONAL.name).resolve() / "gates.json")
PRETOOLUSE = [sys.executable, str(GATE_SCRIPT), "pretooluse"]

# Assembled rather than written out, so this file never itself carries a line
# the gate would refuse to let into a commit.
TRAILER = "Co-" + "Authored-By: Claude Opus 5 <noreply@anthropic.com>"
BIG = b"x" * (512 * 1024 + 1)
FOOTER = "\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)"

# The rules a throwaway repository declares: the git ones, none needing a stack.
TEST_RULES: dict[str, object] = {
    "protected_branch": "main",
    "fresh_base": True,
    "commit_types": ["feat", "fix", "refactor", "perf", "test", "docs", "chore", "build", "ci"],
    "conventions": "The conventions are in the `ship` skill.",
    "forbid_attribution": True,
    "max_file_kb": 512,
}


def declare_rules(directory: Path, rules: dict[str, object] | None = None) -> Path:
    """Write `rules` (TEST_RULES by default) as `directory`'s section of the personal file."""
    path = Path(os.environ["GATES_CONFIG"])
    personal = json.loads(path.read_text()) if path.exists() else {"repositories": {}}
    personal["repositories"][str(directory)] = TEST_RULES if rules is None else rules
    path.write_text(json.dumps(personal))
    return path


def ruled_repository(test: unittest.TestCase) -> Path:
    """A throwaway git repository declaring TEST_RULES, removed after `test`."""
    directory = tempfile.TemporaryDirectory()
    test.addCleanup(directory.cleanup)
    root = Path(directory.name).resolve()
    git(None, "init", "-q", str(root))
    declare_rules(root)
    return root


def clean_env() -> dict[str, str]:
    """The environment git runs in here: nothing inherited from a surrounding hook.

    Under a git hook `GIT_DIR` and `GIT_INDEX_FILE` point at the real repository,
    and a throwaway repo would quietly act on that one instead.
    """
    inherited = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return {**inherited, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def run_gate(
    *arguments: str, stdin: str = "", cwd: Path = PLUGIN_ROOT
) -> subprocess.CompletedProcess:
    """`gate.py <arguments>`, fed `stdin`, in a clean git environment."""
    return subprocess.run(
        [sys.executable, str(GATE_SCRIPT), *arguments],
        input=stdin,
        capture_output=True,
        text=True,
        cwd=cwd,
        env=clean_env(),
    )


def ask(command: str, cwd: Path = PLUGIN_ROOT) -> str:
    """The PreToolUse verdict for one Bash command, as raw stdout."""
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    return run_gate("pretooluse", stdin=payload, cwd=cwd).stdout.strip()


def refusal(command: str, cwd: Path = PLUGIN_ROOT) -> str:
    """Why PreToolUse refuses this command, or an empty string when it lets it run."""
    verdict = ask(command, cwd)
    if not verdict:
        return ""
    output = json.loads(verdict).get("hookSpecificOutput", {})
    return (
        output.get("permissionDecisionReason", "")
        if output.get("permissionDecision") == "deny"
        else ""
    )


def denied(command: str, cwd: Path = PLUGIN_ROOT) -> bool:
    return refusal(command, cwd) != ""


def git(directory: Path | None, *arguments: str) -> None:
    identity = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    prefix = ["-C", str(directory)] if directory else []
    subprocess.run(
        ["git", *prefix, "-c", "commit.gpgsign=false", *arguments],
        check=True,
        capture_output=True,
        env={**clean_env(), **identity},
    )


def commit_file(directory: Path, name: str) -> None:
    (directory / name).write_text(name)
    git(directory, "add", name)
    git(directory, "commit", "-m", f"add {name}")


def stale_main_clones(root: Path) -> tuple[Path, Path]:
    """Two clones of one origin: `developer`, one commit behind, and `fresh`, current."""
    origin = root / "origin.git"
    git(None, "init", "-q", "--bare", "-b", "main", str(origin))

    publisher = root / "publisher"
    git(None, "clone", "-q", str(origin), str(publisher))
    git(publisher, "checkout", "-q", "-b", "main")
    commit_file(publisher, "first")
    git(publisher, "push", "-q", "origin", "main")

    developer = root / "developer"
    git(None, "clone", "-q", str(origin), str(developer))
    declare_rules(developer)

    # Merged elsewhere since the clone: the developer's main no longer matches.
    commit_file(publisher, "second")
    git(publisher, "push", "-q", "origin", "main")

    fresh = root / "fresh"
    git(None, "clone", "-q", str(origin), str(fresh))
    declare_rules(fresh)
    return developer, fresh


def feature_branch_clone(root: Path) -> Path:
    """A clone current with origin, on a feature branch: where a commit is allowed."""
    _developer, fresh = stale_main_clones(root)
    git(fresh, "switch", "-q", "-c", "feat/x")
    return fresh


def staged_verdict(files: dict[str, bytes], env: dict[str, str] | None = None) -> int:
    """Exit code of `gate.py staged-content` over a throwaway repo holding `files`."""
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run(["git", "init", "-q", directory], check=True)
        declare_rules(Path(directory))
        for name, content in files.items():
            (Path(directory) / name).write_bytes(content)
        subprocess.run(["git", "-C", directory, "add", "-A"], check=True)
        result = subprocess.run(
            [sys.executable, str(GATE_SCRIPT), "staged-content"],
            cwd=directory,
            capture_output=True,
            env={**clean_env(), **(env or {})},
        )
    return result.returncode
