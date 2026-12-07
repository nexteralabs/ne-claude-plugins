"""Commit messages, PR titles, and what may be staged."""

import os
import re
import subprocess
from pathlib import Path
from typing import NamedTuple

from .common import current_branch, git_in, report
from .config import Config, Rule, project_at
from .shell import GitCall, git_call, git_calls, hatches, located_commands

SUBJECT_PATTERN = re.compile(
    r"^(?P<type>[a-z]+)(?:\((?P<scope>[a-z0-9._/-]+)\))?(?P<breaking>!)?: (?P<summary>.+)$"
)

CO_AUTHOR_PATTERN = re.compile(r"co-authored-by\s*:", re.IGNORECASE)

# The link survives a copy-paste that strips the emoji.
ROBOT_FOOTER_PATTERN = re.compile(r"🤖|Generated with \[Claude Code\]", re.IGNORECASE)

ADD_DRY_RUN_LINE = re.compile(r"^add '(?P<path>.*)'$")


class PullRequestCall(NamedTuple):
    verb: str
    directory: Path | None


# Subjects git writes itself, or that a rebase writes for you. Holding these to
# Conventional Commits would make `git merge` and `git rebase -i` impossible.
EXEMPT_PREFIXES = ("merge ", "revert ", "fixup!", "squash!", "amend!")

RULES = [
    Rule(
        "protected_branch",
        "A commit on the protected branch: every change starts on its own branch.",
        "on main: git commit -m 'fix: x'  -> refused",
        "ALLOW_MAIN_COMMIT=1",
    ),
    Rule(
        "commit_types",
        "A commit message or PR title that is not a Conventional Commit of these types.",
        "git commit -m 'Fixed the bug'  -> refused; 'fix(tags): keep the draft' passes",
    ),
    Rule(
        "forbid_attribution",
        "A Co-Authored-By trailer or a generated-with footer, in a commit or a PR body.",
        "git commit -m 'fix: x' -m 'Co-Authored-By: …'  -> refused",
    ),
    Rule(
        "max_file_kb",
        "A commit holding a file over this size, `git add` on the same line included.",
        "git add photo.jpg && git commit -m 'feat: x'  -> refused if over the limit",
        "ALLOW_LARGE_FILE=1",
    ),
]

# `-m "$(cat <<'EOF' … EOF)"`: the message is the heredoc's body.
HEREDOC_MESSAGE = re.compile(
    r"\$\(\s*cat\s+<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(?P<body>.*?)\n[ \t]*\2[ \t]*\n", re.DOTALL
)


def conventions(config: Config) -> str:
    """Where the repository writes its conventions down, for the end of a refusal."""
    return f"\n{config.conventions}" if config.conventions else ""


def main_commit_problem(branch: str) -> str:
    return (
        f"You are on `{branch}`. Every change starts on its own "
        f"branch; `{branch}` only moves through a merge.\n"
        "  git switch -c <type>/<what-it-carries>\n"
        "  (deliberate exception: ALLOW_MAIN_COMMIT=1 git commit ...)"
    )


def strip_git_comments(raw: str) -> str:
    """Drop what git itself will drop: comment lines, and everything past the
    scissors line `git commit --verbose` appends."""
    lines: list[str] = []
    for line in raw.splitlines():
        if line.startswith("# ------------------------ >8"):
            break
        if not line.startswith("#"):
            lines.append(line)
    return "\n".join(lines).strip()


def is_exempt(message: str) -> bool:
    lowered = message.lstrip().lower()
    return any(lowered.startswith(prefix) for prefix in EXEMPT_PREFIXES)


def attribution_problems(text: str) -> list[str]:
    problems: list[str] = []
    if CO_AUTHOR_PATTERN.search(text):
        problems.append(
            "The message carries a `Co-Authored-By:` trailer. Commits in this "
            "repository have none. Delete the line."
        )
    if ROBOT_FOOTER_PATTERN.search(text):
        problems.append(
            "The message carries a generated-with footer. Commits in this "
            "repository have no tool attribution. Delete the line."
        )
    return problems


def check_commit_message(
    message: str, config: Config, footer_source: str | None = None
) -> list[str]:
    """Every rule the message breaks, in the order they are worth fixing.

    `footer_source` is where to look for the `BREAKING CHANGE:` footer when it
    is somewhere other than `message` itself. A PR title is checked on its own
    but its footer lives in the body, and without this a legitimately breaking
    `feat(api)!: …` title could only be accepted by dropping the `!` — which
    would drop the major bump from the release notes this file exists to guard.
    """
    problems = attribution_problems(message) if config.forbid_attribution else []
    types = config.commit_types
    if not types or is_exempt(message):
        return problems

    subject = message.splitlines()[0] if message.splitlines() else ""
    match = SUBJECT_PATTERN.match(subject)
    if match is None:
        problems.append(
            f"Subject is not a Conventional Commit: {subject!r}\n"
            "  Expected `type(scope): summary` — e.g. `fix(tags): keep the "
            "draft when the dropdown closes`.\n"
            f"  Types: {', '.join(types)}"
        )
        return problems

    commit_type = match.group("type")
    summary = match.group("summary")

    if commit_type not in types:
        problems.append(
            f"Unknown commit type {commit_type!r}. Release notes are generated "
            f"from these and nothing else: {', '.join(types)}"
        )
    if summary.endswith("."):
        problems.append("Subject ends with a period; it should not.")
    if summary[:1].isupper():
        problems.append(f"Subject summary starts upper case: {summary!r}. Lower case it.")
    if match.group("breaking") and "BREAKING CHANGE:" not in (footer_source or message):
        problems.append(
            "The subject is marked `!` but there is no `BREAKING CHANGE:` "
            "footer saying what breaks."
        )

    return problems


def cmd_commit_msg(argv: list[str]) -> int:
    project = project_at(Path.cwd())
    if project is None:
        return 0
    message = strip_git_comments(Path(argv[0]).read_text())
    return report(check_commit_message(message, project.config), "Commit refused")


def cmd_branch_guard(_argv: list[str]) -> int:
    project = project_at(Path.cwd())
    branch = None if project is None else project.config.protected_branch
    if project is None or branch is None or current_branch(project.root) != branch:
        return 0
    return report([main_commit_problem(branch)], "Commit refused")


def staged_files(directory: Path | None = None) -> list[str]:
    """Paths added, copied or modified in the index — deletions have no content."""
    result = subprocess.run(
        git_in(directory, "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"),
        capture_output=True,
        text=True,
    )
    return [path for path in result.stdout.split("\0") if path]


def staged_sizes(directory: Path | None = None) -> dict[str, int]:
    """The staged content's size (`:path`), not the working tree's: what the commit would hold."""
    sizes: dict[str, int] = {}
    for path in staged_files(directory):
        blob = subprocess.run(git_in(directory, "show", f":{path}"), capture_output=True).stdout
        sizes[path] = len(blob)
    return sizes


def oversized_files(sizes: dict[str, int], config: Config, allow_large: bool) -> list[str]:
    """Files over the size limit, by path."""
    if config.max_file_kb is None or allow_large:
        return []
    return [
        f"`{path}` is {size // 1024} KB, over the {config.max_file_kb} KB "
        "limit. Large files stay out of the repository.\n"
        "  (deliberate exception: ALLOW_LARGE_FILE=1 git commit ...)"
        for path, size in sizes.items()
        if size > config.max_file_kb * 1024
    ]


def cmd_staged_content(_argv: list[str]) -> int:
    project = project_at(Path.cwd())
    if project is None:
        return 0
    allow_large = os.environ.get("ALLOW_LARGE_FILE") == "1"
    return report(oversized_files(staged_sizes(), project.config, allow_large), "Commit refused")


# The Claude Code side: the same rules, read from the Bash command before it runs.


def git_output(directory: Path | None, *arguments: str) -> str:
    return subprocess.run(
        git_in(directory, *arguments), capture_output=True, text=True, stdin=subprocess.DEVNULL
    ).stdout


def added_paths(add: GitCall) -> set[str]:
    """What this `git add` would stage, asked of git itself, repository-relative."""
    listing = git_output(
        add.directory, "-c", "core.quotePath=false", "add", "--dry-run", *add.arguments
    )
    return {match["path"] for match in map(ADD_DRY_RUN_LINE.match, listing.splitlines()) if match}


def tracked_changes(directory: Path | None) -> set[str]:
    """What `commit -a` stages: every tracked file changed since HEAD."""
    listing = git_output(directory, "diff", "--name-only", "--diff-filter=ACM", "-z", "HEAD")
    return {path for path in listing.split("\0") if path}


def working_tree_sizes(root: Path, paths: set[str]) -> dict[str, int]:
    """These files' sizes as they are on disk."""
    sizes: dict[str, int] = {}
    for path in paths:
        try:
            sizes[path] = (root / path).stat().st_size
        except OSError:
            continue  # git cannot stage what cannot be read either
    return sizes


def commits_all(commit: GitCall) -> bool:
    """`commit -a`/`--all`, or a cluster like `-am`: tracked changes are staged."""
    short_flags = [
        argument for argument in commit.arguments if re.fullmatch(r"-[A-Za-z]+", argument)
    ]
    return "--all" in commit.arguments or any("a" in flags.split("m")[0] for flags in short_flags)


def moves_head(call: GitCall) -> bool:
    """A switch, or a checkout of a branch rather than of files (`checkout -- path`)."""
    return call.subcommand == "switch" or (
        call.subcommand == "checkout" and "--" not in call.arguments
    )


def main_commit_refusal(command: str, start: Path) -> str | None:
    """A commit on the protected branch, unless a switch earlier on the line moves off it."""
    for call in filter(None, map(git_call, located_commands(command, start))):
        if moves_head(call):
            return None
        if call.subcommand != "commit" or "ALLOW_MAIN_COMMIT" in call.hatches:
            continue
        project = project_at(call.directory)
        branch = None if project is None else project.config.protected_branch
        if branch is not None and current_branch(project.root) == branch:
            return main_commit_problem(branch)
    return None


def commit_content_refusal(command: str, start: Path) -> str | None:
    """A file over the size limit in what the commit would hold."""
    added = set().union(*map(added_paths, git_calls(command, "add", start)))
    for commit in git_calls(command, "commit", start):
        project = project_at(commit.directory)
        if project is None:
            continue
        pending = added | (tracked_changes(commit.directory) if commits_all(commit) else set())
        # What is about to be staged replaces any older copy already in the index.
        sizes = {
            **staged_sizes(commit.directory),
            **working_tree_sizes(project.root, pending),
        }
        problems = oversized_files(
            sizes, project.config, allow_large="ALLOW_LARGE_FILE" in commit.hatches
        )
        if problems:
            return "\n".join(problems)
    return None


def attribution_refusal(command: str, start: Path) -> str | None:
    """A trailer or footer anywhere on a commit's line, heredoc bodies included."""
    for commit in git_calls(command, "commit", start):
        project = project_at(commit.directory)
        if project is None or not project.config.forbid_attribution:
            continue
        problems = attribution_problems(command)
        if problems:
            return "\n".join(problems) + conventions(project.config)
    return None


def message_values(arguments: list[str]) -> list[str]:
    """Every `-m`/`--message` value, glued (`-mtext`, `-am text`) or not."""
    values: list[str] = []
    for index, argument in enumerate(arguments):
        following = arguments[index + 1] if index + 1 < len(arguments) else None
        if argument.startswith("--message="):
            values.append(argument.partition("=")[2])
        elif argument == "--message" and following is not None:
            values.append(following)
        elif re.fullmatch(r"-[A-Za-z]*m.*", argument) and not argument.startswith("--"):
            glued = argument[argument.index("m") + 1 :]
            values.extend([glued] if glued else [following] if following is not None else [])
    return values


def commit_message(command: str, commit: GitCall) -> str | None:
    """The message as git will write it, or None when it is not on the line (-F, editor)."""
    values = message_values(commit.arguments)
    # With --fixup or --squash, git writes the exempt `fixup!`/`squash!` subject itself.
    if not values or any(arg.startswith(("--fixup", "--squash")) for arg in commit.arguments):
        return None
    heredoc = HEREDOC_MESSAGE.search(command)
    paragraphs: list[str] = []
    for value in values:
        if not value.startswith("$("):
            paragraphs.append(value)
        elif heredoc is None:
            return None
        else:
            paragraphs.append(heredoc.group("body"))
    return "\n\n".join(paragraphs)


def commit_subject_refusal(command: str, start: Path) -> str | None:
    """A message that breaks the repository's rules, when the line carries it."""
    for commit in git_calls(command, "commit", start):
        project = project_at(commit.directory)
        message = commit_message(command, commit)
        if project is None or message is None:
            continue
        problems = check_commit_message(message, project.config)
        if problems:
            return (
                "This commit message breaks the repository's rules:\n"
                + "\n".join(f"- {problem}" for problem in problems)
                + conventions(project.config)
            )
    return None


def pull_request_calls(command: str, start: Path) -> list[PullRequestCall]:
    """Every `gh pr create` or `gh pr edit` the line runs, with where it runs."""
    calls: list[PullRequestCall] = []
    for located in located_commands(command, start):
        _names, words = hatches(located.words)
        if words[:2] == ["gh", "pr"] and words[2:3] in (["create"], ["edit"]):
            calls.append(PullRequestCall(words[2], located.directory))
    return calls
