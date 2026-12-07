"""Python files longer than the limit; ruff has no rule for file length."""

from pathlib import Path

from .common import report, repository_paths
from .config import Project, Rule, project_at

RULES = [
    Rule(
        "python_file_lines",
        "A Python file longer than this, when Claude writes it.",
        "a 1001-line module with a limit of 1000  -> fed back to Claude to split",
    ),
]


def size_problems(project: Project, paths: list[str]) -> list[str]:
    """Python files over the limit among these repository-relative paths."""
    limit = project.config.python_file_lines
    problems: list[str] = []
    for path in paths:
        absolute = project.root / path
        if limit is None or not path.endswith(".py") or not absolute.is_file():
            continue
        length = len(absolute.read_text(errors="replace").splitlines())
        if length > limit:
            problems.append(
                f"`{path}` is {length} lines, over the {limit}-line limit. Split it "
                "by concern now, or file an issue if the split is too big for this change."
            )
    return problems


def cmd_sizes(argv: list[str]) -> int:
    """The named files, or every tracked file when none is named."""
    project = project_at(Path.cwd())
    if project is None:
        return 0
    paths, problems = repository_paths(argv, project.root)
    return report(problems + size_problems(project, paths), "Files too long")
