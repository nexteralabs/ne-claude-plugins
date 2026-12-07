"""Branches cut from a base that lacks origin/<protected branch>."""

import os
import signal
import subprocess
from pathlib import Path
from typing import NamedTuple

from .common import git_in
from .config import Rule, project_at
from .shell import Located, git_call, hatches, located_commands

RULES = [
    Rule(
        "fresh_base",
        "A new branch whose base lacks origin/<protected_branch>: it would carry old code. "
        "origin is fetched first; an unreachable origin refuses too.",
        "git switch -c feat/x on a main behind origin  -> refused; "
        "git switch -c feat/x origin/main passes",
        "ALLOW_STALE_BASE=1",
    ),
]

# Git has no hook before a branch exists, so this is enforced where Claude Code
# creates one. It fails closed: a base that cannot be compared with origin is
# refused. Branches made by other tools (EnterWorktree) are not seen.
ALLOW_STALE_BASE = "ALLOW_STALE_BASE"
FETCH_TIMEOUT_SECONDS = 10
SWITCH_CREATE_FLAGS = {"-c", "-C", "--create", "--force-create"}
CHECKOUT_CREATE_FLAGS = {"-b", "-B"}
BRANCH_NON_CREATE_FLAGS = {
    "-d", "-D", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy", "-l", "--list",
    "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--show-current",
    "--contains", "--no-contains", "--merged", "--no-merged", "--edit-description",
    "-u", "--set-upstream-to", "--unset-upstream", "--points-at", "--format", "--sort",
    "-i", "--ignore-case", "--column", "--no-column",
}  # fmt: skip


class BranchCreation(NamedTuple):
    """A branch a command would create: where it starts, and in which repository."""

    start_point: str
    directory: Path | None


def creation_start_point(subcommand: str, arguments: list[str]) -> str | None:
    """The start point of the branch this git subcommand creates.

    None when it creates none; `HEAD` when it creates one without naming where
    from, which is the case that matters most: the branch starts wherever you
    happen to be standing.
    """
    if subcommand == "branch":
        return branch_start_point(arguments)
    if subcommand == "worktree":
        if not arguments or arguments[0] != "add":
            return None
        return flagged_start_point(arguments, CHECKOUT_CREATE_FLAGS, names_before_start=2)
    if subcommand in {"switch", "checkout"}:
        flags = SWITCH_CREATE_FLAGS if subcommand == "switch" else CHECKOUT_CREATE_FLAGS
        return flagged_start_point(arguments, flags, names_before_start=1)
    return None


def branch_start_point(arguments: list[str]) -> str | None:
    """`git branch <name> [<start>]`; any other form of `git branch` creates nothing."""
    if any(argument.partition("=")[0] in BRANCH_NON_CREATE_FLAGS for argument in arguments):
        return None
    names = [argument for argument in arguments if not argument.startswith("-")]
    if not names:
        return None
    return names[1] if len(names) > 1 else "HEAD"


def flagged_start_point(
    arguments: list[str], create_flags: set[str], names_before_start: int
) -> str | None:
    """The start point after a create flag, past `names_before_start` words.

    One for `switch -c <name>`, two for `worktree add -b <name> <path>`.
    """
    for index, argument in enumerate(arguments):
        flag, _, inline_name = argument.partition("=")
        if not inline_name and argument[:2] in create_flags and len(argument) > 2:
            flag, inline_name = argument[:2], argument[2:]  # `-cfeat`
        if flag not in create_flags:
            continue
        words = [word for word in arguments[index + 1 :] if not word.startswith("-")]
        after_name = words[names_before_start - (1 if inline_name else 0) :]
        return after_name[0] if after_name else "HEAD"
    return None


def branch_created_by(located: Located) -> BranchCreation | None:
    """The branch one command creates, unless it carries the escape hatch."""
    names, bare = hatches(located.words)
    if ALLOW_STALE_BASE in names or not bare:
        return None

    if bare[0] in {"bash", "sh", "zsh"} and "-c" in bare[:-1]:
        script = bare[bare.index("-c") + 1]
        inner = located_commands(script, located.directory)
        return next(filter(None, map(branch_created_by, inner)), None)

    call = git_call(Located(located.directory, bare))
    if call is None:
        return None
    start_point = creation_start_point(call.subcommand, call.arguments)
    return None if start_point is None else BranchCreation(start_point, call.directory)


def new_branch(command: str, start: Path) -> BranchCreation | None:
    """The branch this command would create, or None if it creates none."""
    located = located_commands(command, start)
    return next(filter(None, map(branch_created_by, located)), None)


def fetch_origin(directory: Path | None, branch: str) -> str | None:
    """Why origin could not be fetched, or None when it was.

    Run in its own session so that a timeout takes the ssh or credential helper
    git started down with it: killing git alone leaves them holding the pipes
    open, and the hook would hang well past the timeout. Prompts are off, since
    nothing here can answer one.
    """
    process = subprocess.Popen(
        git_in(directory, "fetch", "--quiet", "origin", branch),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    try:
        _, errors = process.communicate(timeout=FETCH_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        return f"no answer within {FETCH_TIMEOUT_SECONDS} seconds"
    if process.returncode == 0:
        return None
    return errors.strip().splitlines()[-1] if errors.strip() else "no reason given"


def stale_base_problem(command: str, start: Path) -> str | None:
    """Why this command must not create a branch, when its base is not current."""
    creation = new_branch(command, start)
    if creation is not None and creation.directory is None and project_at(start) is not None:
        return "The branch is created where the hook cannot follow, so its base cannot be checked."
    project = None if creation is None else project_at(creation.directory)
    if creation is None or project is None or not project.config.fresh_base:
        return None

    branch = project.config.protected_branch
    remote = f"origin/{branch}"
    unreachable = fetch_origin(creation.directory, branch)
    if unreachable is not None:
        return (
            f"Could not reach origin ({unreachable}), "
            "so the base of the new branch cannot be checked."
        )

    comparison = subprocess.run(
        git_in(creation.directory, "merge-base", "--is-ancestor", remote, creation.start_point),
        capture_output=True,
        text=True,
    )
    if comparison.returncode == 0:
        return None
    if comparison.returncode == 1:
        return (
            f"This branch would start from `{creation.start_point}`, which does not contain "
            f"everything already on `{remote}`. A branch cut from there carries old code, "
            "and its problems show up at the first push.\n"
            f"  git switch {branch} && git pull --ff-only\n"
            "then create the branch from there."
        )
    detail = comparison.stderr.strip() or "unknown ref"
    return (
        f"Could not compare `{creation.start_point}` with `{remote}` ({detail}), "
        "so the base cannot be checked."
    )
