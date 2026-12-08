"""The Claude Code hook: where the gates are called from, for the repository each
command belongs to."""

import json
import shlex
import sys
from pathlib import Path

from .branches import stale_base_problem
from .checklist import checklist_problems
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
from .common import GATE_COMMAND, current_branch, deny
from .config import personal_file, project_at
from .e2e import e2e_problems
from .push import push_refusal
from .shell import git_call, hatches, located_commands

# What a `cd` the hook cannot follow must not hide: anything that writes history or opens a PR.
GATED_GIT = {"commit", "push", "switch", "checkout", "branch", "worktree"}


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


def unreadable_payload() -> int:
    """Without the command there is nothing to judge: refuse only where rules were asked for.

    The hook runs in the session's directory, so that is the repository asked about.
    """
    if project_at(Path.cwd()) is None:
        return 0
    return deny(
        "gates could not read what Claude Code sent this hook, so this command was not "
        "checked. Retry it, or disable the gates plugin for this project "
        "(/plugin, or remove this repository's section from "
        f"{personal_file()})."
    )


def cmd_pretooluse(_argv: list[str]) -> int:
    """Refuse a Bash command before it runs, when it breaks one of REFUSALS.

    Each command on the line is judged by the rules of the repository it runs
    in: the session's directory, then every `cd` and `git -C` before it. A
    repository without a section in the personal file is not checked.
    """
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = None
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    command = tool_input.get("command", "") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return unreadable_payload()

    start = Path(payload.get("cwd") or Path.cwd())
    for refusal in REFUSALS:
        reason = refusal(command, start)
        if reason is not None:
            return deny(reason)
    return 0
