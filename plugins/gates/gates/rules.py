"""Every rule a person can turn on for a repository, explained before they choose."""

from pathlib import Path

from . import branches, checklist, commits, e2e, push
from .config import Config, Rule, personal_file, project_at

ALL_RULES: list[Rule] = [
    *commits.RULES,
    *branches.RULES,
    *push.RULES,
    *checklist.RULES,
    *e2e.RULES,
]


def describe(rule: Rule, config: Config | None) -> str:
    active = config is not None and bool(getattr(config, rule.key))
    lines = [
        f"{'[on] ' if active else '[off]'} {rule.key}",
        f"      refuses:  {rule.refuses}",
        f"      example:  {rule.example}",
    ]
    if rule.hatch:
        lines.append(f"      way out:  {rule.hatch} <command>")
    return "\n".join(lines)


def cmd_rules(_argv: list[str]) -> int:
    project = project_at(Path.cwd())
    config = None if project is None else project.config
    where = (
        f"No section for this repository in {personal_file()}: nothing is checked here."
        if project is None
        else f"Rules turned on for {project.declared} by {personal_file()}:"
    )
    print(where + "\n")
    print("\n\n".join(describe(rule, config) for rule in ALL_RULES))
    return 0
