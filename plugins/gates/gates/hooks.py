"""The Claude Code hooks: where the gates are called from, for the repository each
command or file belongs to."""

import json
import shlex
import subprocess
import sys
from fnmatch import fnmatchcase
from pathlib import Path

from .branches import stale_base_problem
from .checklist import checklist_problems
from .comments import comment_problems
from .commits import (
    ROBOT_FOOTER_PATTERN,
    attribution_refusal,
    check_commit_message,
    commit_content_refusal,
    commit_subject_refusal,
    conventions,
    main_commit_refusal,
    pull_request_calls,
)
from .common import GATE_COMMAND, current_branch, deny, in_service, is_generated, running_services
from .config import Formatter, Project, Rule, project_at
from .e2e import e2e_problems
from .kills import kill_problem
from .push import push_refusal
from .shell import git_call, hatches, located_commands
from .sizes import size_problems

# What a `cd` the hook cannot follow must not hide: anything that writes history or opens a PR.
GATED_GIT = {"commit", "push", "switch", "checkout", "branch", "worktree"}

RULES = [
    Rule(
        "format_on_edit",
        "Nothing is refused: each file Claude writes is formatted and linted by these "
        "commands, and what they cannot fix is fed back to Claude.",
        "Claude writes backend/x.py  -> ruff --fix and ruff format run on it",
    ),
]


def formatter_command(formatter: Formatter, relative: str) -> list[str]:
    run = tuple(part.replace("{path}", relative) for part in formatter.run)
    return in_service(formatter.service, run)


def format_and_lint(project: Project, relative: str) -> list[str]:
    """Run the repository's formatters on one file; what they could not fix, as problems."""
    formatters = [
        formatter
        for formatter in project.config.format_on_edit
        if any(fnmatchcase(relative, pattern) for pattern in formatter.files)
        and not is_generated(relative, project.config)
    ]
    services = {formatter.service for formatter in formatters if formatter.service}
    down = services - running_services(project.root) if services else set()
    if down:
        print(f"{', '.join(sorted(down))} not running: some formatters skipped.", file=sys.stderr)

    problems: list[str] = []
    for formatter in formatters:
        if formatter.service in down:
            continue
        command = formatter_command(formatter, relative)
        result = subprocess.run(command, cwd=project.root, capture_output=True, text=True)
        if result.returncode != 0:
            label = " ".join(formatter.run).replace("{path}", relative)
            problems.append(f"`{label}`:\n{result.stdout}{result.stderr}".strip())
    return problems


def cmd_posttooluse(_argv: list[str]) -> int:
    """Format and lint a file the moment Claude Code writes it, by its repository's rules.

    A formatter whose service is down is skipped with a note rather than
    blocking the edit. Findings that cannot be auto-fixed exit 2, which Claude
    Code feeds back to the model.
    """
    try:
        payload = json.load(sys.stdin)
        file_path = Path(payload["tool_input"]["file_path"]).resolve()
    except (ValueError, KeyError, TypeError):
        return 0
    project = project_at(file_path.parent) if file_path.parent.is_dir() else None
    if project is None or not file_path.is_relative_to(project.root):
        return 0  # no rules declared, or a file outside any repository

    relative = file_path.relative_to(project.root).as_posix()
    problems = format_and_lint(project, relative)
    problems += comment_problems(project, [relative])
    problems += size_problems(project, [relative])
    if problems:
        print("\n\n".join(problems), file=sys.stderr)
        return 2
    return 0


def title_in(command: str) -> str | None:
    """The value of `--title`/`-t` in a gh invocation, when it can be read."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None
    for index, token in enumerate(tokens):
        if token in {"--title", "-t"} and index + 1 < len(tokens):
            return tokens[index + 1]
        if token.startswith("--title="):
            return token.split("=", 1)[1]
    return None


def kill_refusal(command: str, start: Path) -> str | None:
    """Not tied to a repository: the rule follows the one the session works in."""
    project = project_at(start)
    if project is None or not project.config.forbid_blind_kill:
        return None
    problem = kill_problem(command)
    if problem is None:
        return None
    return (
        problem + "\n\nKill a PID this session started and wrote down, or "
        "leave the process alone and use the server that is already up. If "
        "you genuinely mean to kill by pattern, say so: "
        "ALLOW_BLIND_KILL=1 <command>"
    )


def unknown_directory_refusal(command: str, start: Path) -> str | None:
    """A gated command after a `cd` the hook cannot follow: its rules cannot be found.

    Only where the session's own repository declares rules: elsewhere nothing is checked.
    """
    if project_at(start) is None:
        return None
    for located in located_commands(command, start):
        names, words = hatches(located.words)
        call = git_call(located)
        if call is not None:
            unknown = call.directory is None and call.subcommand in GATED_GIT
        else:
            opens_pr = words[:2] == ["gh", "pr"] and words[2:3] in (["create"], ["edit"])
            unknown = located.directory is None and opens_pr
        if unknown and "ALLOW_UNKNOWN_DIR" not in names:
            return (
                f"`{' '.join(words)}` runs where the hook cannot follow: after a `cd` the "
                "shell expands ($VAR, a glob, `cd -`) or to a directory that does not "
                "exist, so its repository and rules cannot be checked. Write the path "
                "out, or run it unchecked: ALLOW_UNKNOWN_DIR=1 <command>"
            )
    return None


def stale_base_refusal(command: str, start: Path) -> str | None:
    problem = stale_base_problem(command, start)
    if problem is None:
        return None
    return (
        problem + "\n\nIf you really mean it (working offline, or stacking this branch "
        "on another on purpose): ALLOW_STALE_BASE=1 <command>"
    )


def pr_text_refusal(command: str, start: Path) -> str | None:
    """The body's footer and the title's shape, on `gh pr create` and `gh pr edit`."""
    for call in pull_request_calls(command, start):
        project = project_at(call.directory)
        if project is None:
            continue
        if project.config.forbid_attribution and ROBOT_FOOTER_PATTERN.search(command):
            return (
                "This PR body carries a generated-with footer. PRs in this repository "
                "have no tool attribution. Rewrite the body without it."
                + conventions(project.config)
            )
        title = title_in(command)
        problems = [] if title is None else check_commit_message(title, project.config, command)
        if problems:
            return (
                "The PR title becomes the commit on the main branch under squash "
                "merge, so it follows the same rules.\n"
                + "\n".join(f"- {problem}" for problem in problems)
                + conventions(project.config)
            )
    return None


def pr_create_refusal(command: str, start: Path) -> str | None:
    """An unfinished workflow, on `gh pr create` only."""
    for call in pull_request_calls(command, start):
        project = project_at(call.directory)
        if call.verb != "create" or project is None:
            continue
        branch = current_branch(project.root)
        problems = checklist_problems(project, branch) + e2e_problems(project)
        if problems:
            return (
                f"The workflow for `{branch}` is not finished:\n"
                + "\n".join(f"- {problem}" for problem in problems)
                + f"\n\nWalk the remaining steps, then record each one, from {project.root}:\n"
                f"  {GATE_COMMAND} checklist done <step>\n"
                f"  {GATE_COMMAND} checklist na <step> <reason>"
            )
    return None


# In the git hooks' order: pre-commit, commit-msg, then the PR and the push.
REFUSALS = (
    kill_refusal,
    unknown_directory_refusal,
    stale_base_refusal,
    main_commit_refusal,
    commit_content_refusal,
    attribution_refusal,
    commit_subject_refusal,
    pr_text_refusal,
    pr_create_refusal,
    push_refusal,
)


def cmd_pretooluse(_argv: list[str]) -> int:
    """Refuse a Bash command before it runs, when it breaks one of REFUSALS.

    Each command on the line is judged by the rules of the repository it runs
    in: the session's directory, then every `cd` and `git -C` before it. A
    repository without `.claude/workflow/gates.json` declares no rules.
    """
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        # A crash would let the command run unchecked: say so rather than fail open.
        print(
            json.dumps(
                {
                    "systemMessage": "workflow gate: the hook payload could not be "
                    "read, so the commit and PR rules were NOT checked for this command"
                }
            )
        )
        return 0

    command = payload.get("tool_input", {}).get("command", "")
    start = Path(payload.get("cwd") or Path.cwd())
    for refusal in REFUSALS:
        reason = refusal(command, start)
        if reason is not None:
            return deny(reason)
    return 0
