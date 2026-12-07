"""Every rule a repository can turn on, explained: what an install shows before it asks."""

from pathlib import Path

from . import branches, checklist, comments, commits, e2e, hooks, kills, push, sizes
from .config import CONFIG_FILE, Config, Rule, project_at

ALL_RULES: list[Rule] = [
    *commits.RULES,
    *branches.RULES,
    *kills.RULES,
    *push.RULES,
    *checklist.RULES,
    *e2e.RULES,
    *hooks.RULES,
    *comments.RULES,
    *sizes.RULES,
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
        f"No {CONFIG_FILE} here: nothing is checked in this repository."
        if project is None
        else f"Rules turned on by {project.root / CONFIG_FILE}:"
    )
    print(where + "\n")
    print("\n\n".join(describe(rule, config) for rule in ALL_RULES))
    return 0
