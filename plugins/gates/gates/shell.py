"""Reading a Bash command the way the shell will: commands, words, assignments,
and the directory each command runs in."""

import re
import shlex
from pathlib import Path
from typing import NamedTuple

# Quotes keep a commit body that quotes a command from counting as one.
COMMAND_PUNCTUATION = ";&|()\n"
ENV_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")
# The body of a heredoc is data; only the line that opens it is read.
HEREDOC_BODY = re.compile(
    r"(<<-?[ \t]*(['\"]?)(\w+)\2[^\n]*)\n.*?\n[ \t]*\3[ \t]*(?=\n|$)", re.DOTALL
)
# `2>&1` and `&>` carry an `&` the lexer would take for a separator.
DESCRIPTOR_DUPLICATION = re.compile(r"(?<![\w&])\d*>&(?:\d+|-)")
BOTH_STREAMS = re.compile(r"&(>>?)")
# An unquoted target has no space: a quoted `-m "<wip> fix"` stays a word.
REDIRECTION = re.compile(r"^\d*(?:>>?|<)(?P<target>\S*)$")
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
# What the shell would expand before `cd` sees it, which the hook cannot.
UNFOLLOWABLE = re.compile(r"[$`*?\[]")


class Located(NamedTuple):
    """One command, and where it runs: None after a `cd` the hook cannot follow."""

    directory: Path | None
    words: list[str]


class GitCall(NamedTuple):
    """One `git` command: its escape hatches, the directory it acts on, what it runs."""

    hatches: set[str]
    directory: Path | None
    subcommand: str
    arguments: list[str]


def without_redirections(words: list[str]) -> list[str]:
    """The words of one command, minus `> file`, `2>/dev/null` and the like."""
    kept: list[str] = []
    skip_target = False
    for word in words:
        if skip_target:
            skip_target = False
            continue
        redirection = REDIRECTION.match(word)
        if redirection is None:
            kept.append(word)
        elif not redirection.group("target"):
            skip_target = True
    return kept


def separated_commands(command: str) -> list[tuple[str, list[str]]]:
    """The commands in a line, each with the separators read just before it.

    Separators split, quotes protect: `git commit -m "git switch -c x"` is one
    command with one quoted word, not two commands. A line that stops parsing
    (an unbalanced quote) yields what was read before it.
    """
    command = HEREDOC_BODY.sub(r"\1", command)
    command = BOTH_STREAMS.sub(r"\1", DESCRIPTOR_DUPLICATION.sub(" ", command))
    lexer = shlex.shlex(command, posix=True, punctuation_chars=COMMAND_PUNCTUATION)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    commands: list[tuple[str, list[str]]] = [("", [])]
    try:
        for word in lexer:
            if not all(character in COMMAND_PUNCTUATION for character in word):
                commands[-1][1].append(word)
            elif commands[-1][1]:
                commands.append((word, []))
            else:
                commands[-1] = (commands[-1][0] + word, [])
    except ValueError:
        pass
    return [(separators, without_redirections(words)) for separators, words in commands if words]


def command_words(command: str) -> list[list[str]]:
    """The commands in a line, each as a list of words."""
    return [words for _separators, words in separated_commands(command)]


def hatches(words: list[str]) -> tuple[set[str], list[str]]:
    """The `NAME=1` assignments in front of one command, and the command after them.

    `env` in front is skipped like an assignment. Only this command's own
    prefix counts: an assignment in another command or a comment is not read.
    """
    names: set[str] = set()
    while words and (ENV_ASSIGNMENT.match(words[0]) or words[0] == "env"):
        name, _, value = words[0].partition("=")
        if value == "1":
            names.add(name)
        words = words[1:]
    return names, words


def followed(directory: Path | None, target: str | None) -> Path | None:
    """Where `cd target` lands from `directory`, or None when the hook cannot tell."""
    if target is None:
        return Path.home()
    if target == "-" or UNFOLLOWABLE.search(target):
        return None
    path = Path(target).expanduser()
    if path.is_absolute():
        return path.resolve()
    return None if directory is None else (directory / path).resolve()


def changed_directory(directory: Path | None, words: list[str]) -> Path | None:
    """Where `cd`/`pushd` leaves the shell: a target that is not a directory stays unknown,
    since a failed `cd` followed by `;` leaves the shell where it was."""
    targets = [word for word in words[1:] if not word.startswith("-") or word == "-"]
    if len(targets) > 1:
        return None
    landed = followed(directory, next(iter(targets), None))
    return landed if landed is not None and landed.is_dir() else None


def located_commands(command: str, start: Path | None) -> list[Located]:
    """The commands in a line, each with the directory the `cd`s before it lead to.

    A `cd` inside `( … )` ends with the subshell; `popd` returns to its `pushd`.
    """
    directory = start
    subshells: list[Path | None] = []
    pushed: list[Path | None] = []
    located: list[Located] = []
    for separators, words in separated_commands(command):
        for separator in separators:
            if separator == "(":
                subshells.append(directory)
            elif separator == ")" and subshells:
                directory = subshells.pop()
        located.append(Located(directory, words))
        _names, bare = hatches(words)
        if bare[:1] == ["pushd"]:
            pushed.append(directory)
        if bare[:1] in (["cd"], ["pushd"]):
            directory = changed_directory(directory, bare)
        elif bare[:1] == ["popd"]:
            directory = pushed.pop() if pushed else None
    return located


def global_options(words: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """git's options before the subcommand, as (name, value) in order, and what follows."""
    options: list[tuple[str, str]] = []
    rest = words
    while rest and rest[0].startswith("-"):
        name, equals, value = rest[0].partition("=")
        if name in GIT_OPTIONS_WITH_VALUE and not equals:
            value = rest[1] if len(rest) > 1 else ""
            rest = rest[2:]
        else:
            rest = rest[1:]
        options.append((name, value))
    return options, rest


def git_directory(directory: Path | None, options: list[tuple[str, str]]) -> Path | None:
    """The working tree git acts on: `-C`, then `--work-tree`, or `--git-dir`'s parent."""
    work_tree = git_dir = None
    for name, value in options:
        if name == "-C":
            directory = followed(directory, value)
        elif name == "--work-tree":
            work_tree = value
        elif name == "--git-dir":
            git_dir = value
    if work_tree is not None:
        return followed(directory, work_tree)
    if git_dir is not None:
        repository = followed(directory, git_dir)
        return repository.parent if repository and repository.name == ".git" else None
    return directory


def git_call(located: Located) -> GitCall | None:
    """The git command these words run, past its assignments and global options."""
    names, words = hatches(located.words)
    if not words or words[0] != "git":
        return None
    options, rest = global_options(words[1:])
    if not rest:
        return None
    return GitCall(names, git_directory(located.directory, options), rest[0], rest[1:])


def git_calls(command: str, subcommand: str, start: Path | None) -> list[GitCall]:
    """Every `git <subcommand>` the line runs."""
    calls = (git_call(located) for located in located_commands(command, start))
    return [call for call in calls if call is not None and call.subcommand == subcommand]
