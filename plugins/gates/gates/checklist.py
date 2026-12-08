"""The per-branch checklist of steps nothing else can verify."""

import re
import sys
from pathlib import Path

from .common import GATE_COMMAND, current_branch, report
from .config import Project, Rule, project_at
from .e2e import e2e_problems

RULES = [
    Rule(
        "checklist",
        "gh pr create while a step nothing can verify (a review, a UX pass) is not marked "
        "done or n/a with a reason.",
        "gh pr create with ux-pass unmarked  -> refused; "
        "gate.py checklist done ux-pass, then it passes",
    ),
]


def checklist_path(project: Project, branch: str) -> Path:
    """One file per branch. `/` is not usable in a filename, so it folds to
    `-`; two branches colliding on that would share a checklist, which is a
    great deal less bad than refusing to have one."""
    return project.state / f"{branch.replace('/', '-')}.md"


def checklist_template(project: Project, branch: str) -> str:
    lines = [
        f"# Workflow — {branch}",
        "",
        "Mark each step before opening the PR:",
        "",
        "  `- [x] name` — done",
        "  `- [-] name — n/a: <reason>` — genuinely does not apply to this branch",
        "",
    ]
    lines += [f"- [ ] {step.name} — {step.description}" for step in project.config.checklist]
    lines.append("")
    return "\n".join(lines)


def read_checklist(project: Project, branch: str) -> dict[str, str]:
    """Map each step name to its raw marker line, for whatever is present."""
    path = checklist_path(project, branch)
    if not path.exists():
        return {}
    entries: dict[str, str] = {}
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped.startswith("- ["):
            continue
        for step in project.config.checklist:
            if re.match(rf"^- \[.\]\s+{re.escape(step.name)}\b", stripped):
                entries[step.name] = stripped
                break
    return entries


def checklist_problems(project: Project, branch: str) -> list[str]:
    if not project.config.checklist:
        return []
    path = checklist_path(project, branch)
    if not path.exists():
        return [
            f"No workflow checklist for `{branch}`.\n"
            f"  Create it:  {GATE_COMMAND} checklist init\n"
            "  Then mark each step done, or n/a with a reason."
        ]

    entries = read_checklist(project, branch)
    problems: list[str] = []
    for name, description in project.config.checklist:
        line = entries.get(name)
        if line is None:
            problems.append(f"`{name}` is missing from the checklist ({description}).")
        elif line.startswith("- [ ]"):
            problems.append(f"`{name}` is not marked: {description}")
        elif line.startswith("- [-]") and "n/a:" not in line:
            problems.append(f"`{name}` is marked n/a without a reason after `n/a:`.")
    return problems


def mark_step(project: Project, branch: str, name: str, marker: str, note: str) -> None:
    path = checklist_path(project, branch)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(checklist_template(project, branch))

    description = dict(project.config.checklist)[name]
    replacement = f"- [{marker}] {name} — {note or description}"
    lines = path.read_text().splitlines()
    for index, line in enumerate(lines):
        if re.match(rf"^- \[.\]\s+{re.escape(name)}\b", line.strip()):
            lines[index] = replacement
            break
    else:
        lines.append(replacement)
    path.write_text("\n".join(lines) + "\n")


def init_checklist(project: Project, branch: str) -> int:
    path = checklist_path(project, branch)
    if path.exists():
        print(f"Already there: {path}")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(checklist_template(project, branch))
    # The checklist sits in the personal state directory, outside the repository.
    print(f"Created {path}")
    return 0


def record_step(project: Project, branch: str, action: str, argv: list[str]) -> int:
    """`done <step> [note]` or `na <step> <reason>`."""
    names = [step.name for step in project.config.checklist]
    name = argv[0] if argv else ""
    if name not in names:
        print(f"Unknown step {name!r}. Known: {', '.join(names)}", file=sys.stderr)
        return 1
    note = " ".join(argv[1:])
    if action == "na" and not note:
        print("`na` needs a reason.", file=sys.stderr)
        return 1
    if action == "na":
        mark_step(project, branch, name, "-", f"n/a: {note}")
    else:
        mark_step(project, branch, name, "x", note)
    print(f"{name}: {'n/a' if action == 'na' else 'done'}")
    return 0


def cmd_checklist(argv: list[str]) -> int:
    project = project_at(Path.cwd())
    if project is None or not project.config.checklist:
        print("This repository declares no checklist.", file=sys.stderr)
        return 1
    branch = current_branch(project.root)
    action = argv[0] if argv else "show"

    if action == "init":
        return init_checklist(project, branch)
    if action in {"done", "na"}:
        return record_step(project, branch, action, argv[1:])
    if action == "check":
        return report(
            checklist_problems(project, branch) + e2e_problems(project),
            f"Workflow incomplete on `{branch}`",
        )

    path = checklist_path(project, branch)
    print(path.read_text() if path.exists() else f"No checklist for `{branch}`.")
    return 0
