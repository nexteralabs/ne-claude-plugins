"""What every gate shares: how a refusal is said, and what a repository is asked."""

import json
import subprocess
import sys
from pathlib import Path

# An invocation, not a mention: a command that only quotes the words is not one.
# The assignment prefix is what lets `ALLOW_MAIN_COMMIT=1 git commit` be seen.
INVOCATION = r"(?:^|[;&|]\s*|\n\s*)(?:[A-Za-z_]\w*=(?:\"[^\"]*\"|'[^']*'|\S*)\s+)*"

GATE_SCRIPT = Path(__file__).resolve().parents[1] / "gate.py"
# The full interpreter path: the `python3` on PATH may be older than the one uv picked.
GATE_COMMAND = f"{sys.executable} {GATE_SCRIPT}"


def git_in(directory: str | Path | None, *arguments: str) -> list[str]:
    return ["git", *(["-C", str(directory)] if directory else []), *arguments]


def current_branch(root: Path) -> str:
    """The checked-out branch, or an empty string on a detached HEAD.

    `symbolic-ref` rather than `rev-parse`: it also names the branch of a repository
    with no commit yet, whose first commit `rev-parse` would let onto main.
    """
    result = subprocess.run(
        ["git", "symbolic-ref", "--short", "-q", "HEAD"],
        capture_output=True,
        text=True,
        cwd=root,
    )
    return result.stdout.strip()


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
