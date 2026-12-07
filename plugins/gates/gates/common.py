"""What every gate shares: how a refusal is said, and what a repository is asked."""

import json
import subprocess
import sys
from pathlib import Path

from .config import Config

# An invocation, not a mention: a command that only quotes the words is not one.
# The assignment prefix is what lets `ALLOW_MAIN_COMMIT=1 git commit` be seen.
INVOCATION = r"(?:^|[;&|]\s*|\n\s*)(?:[A-Za-z_]\w*=(?:\"[^\"]*\"|'[^']*'|\S*)\s+)*"

GATE_SCRIPT = Path(__file__).resolve().parents[1] / "gate.py"
# How to run this gate.py again, whichever repository the message is about.
GATE_COMMAND = f"{Path(sys.executable).name} {GATE_SCRIPT}"


def git_in(directory: str | Path | None, *arguments: str) -> list[str]:
    return ["git", *(["-C", str(directory)] if directory else []), *arguments]


def current_branch(root: Path) -> str:
    """The checked-out branch, or an empty string on a detached HEAD."""
    result = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True,
        text=True,
        cwd=root,
    )
    branch = result.stdout.strip()
    return "" if branch == "HEAD" else branch


def files_changed_on_branch(root: Path, base: str) -> list[str]:
    """Everything this branch touches, committed or not."""
    ranges = [
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        ["git", "diff", "--name-only", "HEAD"],
    ]
    changed: set[str] = set()
    for command in ranges:
        result = subprocess.run(command, capture_output=True, text=True, cwd=root)
        changed.update(line for line in result.stdout.splitlines() if line)
    return sorted(changed)


def report(problems: list[str], header: str) -> int:
    if not problems:
        return 0
    print(f"\n✗ {header}\n", file=sys.stderr)
    for problem in problems:
        print(f"  • {problem}", file=sys.stderr)
    print("", file=sys.stderr)
    return 1


def is_generated(path: str, config: Config) -> bool:
    return path.startswith(config.generated)


def running_services(root: Path) -> set[str]:
    """Compose services that are up, or an empty set when docker cannot say."""
    try:
        result = subprocess.run(
            ["docker", "compose", "ps", "--status", "running", "--services"],
            cwd=root,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return set()
    return set(result.stdout.split()) if result.returncode == 0 else set()


def in_service(service: str | None, command: tuple[str, ...]) -> list[str]:
    """`command` as it runs: inside a compose service, or on the host when none is named."""
    return ["docker", "compose", "exec", "-T", service, *command] if service else list(command)


def deny(reason: str) -> int:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )
    return 0


def repository_paths(argv: list[str], root: Path) -> tuple[list[str], list[str]]:
    """The named files as repository-relative paths, or every tracked file when none
    is named; and a problem for each name that is not a file in the repository."""
    problems: list[str] = []
    paths: list[str] = []
    for argument in argv:
        absolute = Path(argument).resolve()
        if absolute.is_file() and absolute.is_relative_to(root):
            paths.append(absolute.relative_to(root).as_posix())
        else:
            problems.append(f"`{argument}` is not a file in this repository.")
    if not argv:
        tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True, cwd=root)
        paths = tracked.stdout.splitlines()
    return paths, problems
