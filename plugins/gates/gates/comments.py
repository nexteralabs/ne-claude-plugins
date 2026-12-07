"""Comment blocks longer than the limit."""

import re
from pathlib import Path

from .common import is_generated, report, repository_paths
from .config import Config, Project, Rule, project_at

RULES = [
    Rule(
        "comment_block_lines",
        "A comment block longer than this in a file Claude writes (Python, shell, TS, CSS). "
        "Docstrings and JSDoc do not count.",
        "a 4-line # comment with a limit of 3  -> fed back to Claude to shorten",
    ),
]

DIRECTIVE = re.compile(
    r"^(?:#!|(?:#|//|/\*)\s*"
    r"(?:fmt:|noqa|type:\s*ignore|pragma|ruff:|shellcheck|oxlint-|eslint-|@ts-|prettier-))"
)


def comment_style(path: str, config: Config) -> str | None:
    """`#`, `//` (with `/* */` and JSDoc), `/*` alone, or None for a file not checked."""
    if is_generated(path, config):
        return None
    suffix = Path(path).suffix
    if suffix in {".py", ".sh"}:
        return "#"
    return {".ts": "//", ".tsx": "//", ".css": "/*"}.get(suffix)


def comment_line_kinds(text: str, style: str) -> list[bool | None]:
    """Per line: True for comment that counts, False for anything that ends a block,
    None for a tool directive, which neither counts nor ends one.

    JSDoc (`/** */` in TypeScript) is documentation, like a docstring: not counted.
    """
    kinds: list[bool | None] = []
    open_block: bool | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if open_block is not None:
            kinds.append(open_block)
            if "*/" in stripped:
                open_block = None
        elif style != "#" and stripped.startswith(("/*", "{/*")):
            is_jsdoc = style == "//" and stripped.startswith("/**")
            if stripped.rfind("/*") > stripped.rfind("*/"):
                open_block = not is_jsdoc
                kinds.append(open_block)
            else:
                kinds.append(None if DIRECTIVE.match(stripped) else not is_jsdoc)
        elif DIRECTIVE.match(stripped):
            kinds.append(None)
        else:
            kinds.append(style != "/*" and stripped.startswith(style))
    return kinds


def long_comments(text: str, style: str, limit: int) -> list[tuple[int, int]]:
    """(first line, length) of every comment block over the limit."""
    found: list[tuple[int, int]] = []
    first, run = 0, 0
    for number, kind in enumerate([*comment_line_kinds(text, style), False], start=1):
        if kind is None:
            continue
        if kind:
            first = first or number
            run += 1
            continue
        if run > limit:
            found.append((first, run))
        first, run = 0, 0
    return found


def comment_problems(project: Project, paths: list[str]) -> list[str]:
    """Comment blocks over the limit in these repository-relative paths.

    The check measures length; whether a comment is needed stays a judgment call.
    """
    limit = project.config.comment_block_lines
    problems: list[str] = []
    for path in paths:
        style = comment_style(path, project.config)
        absolute = project.root / path
        if limit is None or style is None or not absolute.is_file():
            continue
        text = absolute.read_text(errors="replace")
        for first, length in long_comments(text, style, limit):
            problems.append(
                f"`{path}:{first}`: a comment of {length} lines. Keep only what the code "
                f"cannot say, in {limit} lines at most; the story goes in the commit."
            )
    return problems


def cmd_comments(argv: list[str]) -> int:
    """The named files, or every tracked file when none is named."""
    project = project_at(Path.cwd())
    if project is None:
        return 0
    paths, problems = repository_paths(argv, project.root)
    return report(problems + comment_problems(project, paths), "Comments too long")
