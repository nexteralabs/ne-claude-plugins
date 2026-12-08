#!/usr/bin/env python3
"""A repository's workflow rules, enforced by things that run.

Advisory text loses to whatever else is in context at that moment; a non-zero
exit code does not. So the rules live in `gates/`, one module per concern, and
this file is the command line the places that can refuse call:

  - the Claude Code `PreToolUse` hook, before each Bash command
  - git hooks, where a repository wires them in

Which rules apply is each person's choice, per repository, in their own
`~/.claude/gates.json` (or `GATES_CONFIG`); a repository without a section there
is not checked. Every command is judged by the repository it runs in.
`gate.py rules` lists them all, with what each refuses and its way out.

Two kinds of rule, deliberately kept apart:

  - **Facts that can be read.** The commit message, the branch, the PR body.
    Read them and refuse. Never ask anyone to *declare* one of these: a
    declaration records a claim, and the claim is what goes wrong.
  - **Steps nobody can verify from outside.** Whether a UX pass really
    happened. Nothing to read, so the fallback is a per-branch checklist that
    has to be filled before a pull request can be opened. Weaker on purpose —
    it is the last resort, not the default.

Steps move from the second kind to the first whenever something can be made to
leave evidence, as the e2e receipt did.
"""

import io
import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parent
SELF_TEST = f"{sys.executable} -m unittest discover -s {WORKFLOW / 'tests'} -t {WORKFLOW}"
# In front of a command, as `gates.shell.hatches` reads it: not quoted inside another.
BROKEN_GATE_HATCH = re.compile(
    r"(?:^|[;&|(]\s*|\n\s*)(?:[A-Za-z_]\w*=\S*\s+)*ALLOW_BROKEN_GATE=1\s"
)


def load_commands() -> dict[str, Callable[[list[str]], int]]:
    """The gates, imported here so that one which no longer imports can still refuse."""
    from gates.checklist import cmd_checklist
    from gates.commits import cmd_branch_guard, cmd_commit_msg, cmd_staged_content
    from gates.e2e import cmd_e2e_receipt
    from gates.hooks import cmd_pretooluse
    from gates.push import cmd_pre_push
    from gates.rules import cmd_rules

    return {
        "commit-msg": cmd_commit_msg,
        "branch-guard": cmd_branch_guard,
        "staged-content": cmd_staged_content,
        "checklist": cmd_checklist,
        "pre-push": cmd_pre_push,
        "e2e-receipt": cmd_e2e_receipt,
        "rules": cmd_rules,
        "pretooluse": cmd_pretooluse,
    }


def is_config_error(error: Exception) -> bool:
    """By name: `gates.config` may be the module that failed to import."""
    return type(error).__name__ == "ConfigError"


def rules_asked_for(payload: str) -> bool:
    """Whether the session's repository has a section, so that broken gates refuse only there.

    Without a personal file nobody asked for anything. With one that cannot be read,
    or a `gates.config` that broke, there is no telling, so it counts as asked.
    """
    personal = Path(os.environ.get("GATES_CONFIG") or "~/.claude/gates.json").expanduser()
    if not personal.exists():
        return False
    try:
        from gates.config import project_at

        try:
            parsed = json.loads(payload)
        except ValueError:
            parsed = None
        directory = parsed.get("cwd") if isinstance(parsed, dict) else None
        return project_at(Path(directory if isinstance(directory, str) else Path.cwd())) is not None
    except Exception:
        return True


def refuse_broken_gates(payload: str, error: Exception) -> int:
    """Deny: an exit 1 is a non-blocking error to Claude Code, which would run the command.

    Written out here rather than through `gates.common.deny` or `gates.shell`:
    either may be the module that broke.
    """
    try:
        command = str(json.loads(payload)["tool_input"]["command"])
    except (ValueError, KeyError, TypeError):
        command = ""
    if BROKEN_GATE_HATCH.search(command + "\n") or not rules_asked_for(payload):
        return 0
    if is_config_error(error):
        reason = (
            f"{error}\nFix the file, or run the command unchecked: ALLOW_BROKEN_GATE=1 <command>"
        )
    else:
        reason = (
            f"The gates crashed ({type(error).__name__}: {error}), so this command was not "
            f"checked. Fix them ({SELF_TEST}), or run the command unchecked: "
            "ALLOW_BROKEN_GATE=1 <command>"
        )
    decision = {"hookEventName": "PreToolUse", "permissionDecision": "deny"}
    print(json.dumps({"hookSpecificOutput": {**decision, "permissionDecisionReason": reason}}))
    return 0


def pretooluse() -> int:
    """The Bash hook, with every failure on the way turned into a refusal."""
    payload = sys.stdin.read()
    sys.stdin = io.StringIO(payload)
    try:
        return load_commands()["pretooluse"]([])
    except Exception as error:
        return refuse_broken_gates(payload, error)


def main() -> int:
    if sys.argv[1:2] == ["pretooluse"]:
        return pretooluse()
    commands = load_commands()
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        print(f"usage: gate.py {{{','.join(commands)}}} [args]", file=sys.stderr)
        return 2
    try:
        return commands[sys.argv[1]](sys.argv[2:])
    except Exception as error:
        if not is_config_error(error):
            raise
        print(error, file=sys.stderr)
        return 2  # refuses in a git hook


if __name__ == "__main__":
    sys.exit(main())
