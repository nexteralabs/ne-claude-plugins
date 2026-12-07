"""The checks a push must pass, run once: from Claude Code before the push, or the git hook."""

import hashlib
import json
import subprocess
import time
from pathlib import Path

from .common import git_in, in_service, report, running_services
from .config import Check, Project, Rule, project_at
from .shell import git_calls

RULES = [
    Rule(
        "push_checks",
        "A push while one of these checks fails, or while the service it runs in is down.",
        "git push with a failing unit test  -> refused, with the test output",
        "SKIP_PREPUSH=1",
    ),
]

RECEIPT_NAME = "push-checked.json"
# Under the hook's 300 s timeout: a hook killed for time lets the push through unchecked.
CHECKS_BUDGET_SECONDS = 240


def service_down(service: str, labels: list[str]) -> str:
    return (
        f"`{service}` is not running, so {', '.join(f'`{label}`' for label in labels)} "
        "cannot run.\n"
        "  Start it with `docker compose up -d`, or push with SKIP_PREPUSH=1 if you mean to."
    )


def push_checks(project: Project) -> tuple[list[Check], list[str]]:
    """The checks that can run now, and why the push must wait when one cannot.

    A check whose service is down is skipped when it says so, refused otherwise.
    """
    checks = project.config.push_checks
    up = running_services(project.root) if any(check.service for check in checks) else set()
    runnable: list[Check] = []
    blocked: dict[str, list[str]] = {}
    for check in checks:
        if check.service is None or check.service in up:
            runnable.append(check)
        elif check.if_service_down == "refuse":
            blocked.setdefault(check.service, []).append(check.label)
    return runnable, [service_down(service, labels) for service, labels in blocked.items()]


def tree_fingerprint(root: Path) -> str:
    """HEAD plus every uncommitted change: what the checks actually ran against.

    Always read from the repository root, as the git hook does: `ls-files` paths
    depend on the directory it runs in.
    """
    parts = [
        ["rev-parse", "HEAD"],
        ["diff", "HEAD", "--binary"],
        ["ls-files", "--others", "--exclude-standard"],
    ]
    digest = hashlib.sha256()
    for arguments in parts:
        digest.update(subprocess.run(git_in(root, *arguments), capture_output=True).stdout)
    return digest.hexdigest()


def already_checked(project: Project, checks: list[Check]) -> bool:
    """This exact tree passed these checks: one skipped with its service down did not."""
    try:
        receipt = json.loads((project.state / RECEIPT_NAME).read_text())
    except (OSError, ValueError):
        return False
    passed = set(receipt.get("checks", []))
    return receipt.get("fingerprint") == tree_fingerprint(project.root) and all(
        check.label in passed for check in checks
    )


def cmd_pre_push(_argv: list[str]) -> int:
    """The git hook's run, skipped when Claude Code checked this exact tree before pushing."""
    project = project_at(Path.cwd())
    if project is None or not project.config.push_checks:
        return 0
    checks, problems = push_checks(project)
    if already_checked(project, checks):
        print("→ already checked before this push (Claude Code PreToolUse)")
        return 0
    if problems:
        return report(problems, "Push refused")

    for check in checks:
        print(f"→ {check.label}")
        if subprocess.run(in_service(check.service, check.run), cwd=project.root).returncode:
            return report(
                [f"`{check.label}` failed. Fix it, or push with SKIP_PREPUSH=1 if you mean to."],
                "Push refused",
            )
    return 0


def run_checks(project: Project) -> str | None:
    """Why the push must not go, after running every check that can run."""
    checks, problems = push_checks(project)
    if problems:
        return "\n".join(problems)

    deadline = time.monotonic() + CHECKS_BUDGET_SECONDS
    for check in checks:
        try:
            result = subprocess.run(
                in_service(check.service, check.run),
                cwd=project.root,
                capture_output=True,
                text=True,
                timeout=max(deadline - time.monotonic(), 1),
            )
        except subprocess.TimeoutExpired:
            return (
                f"`{check.label}` did not finish within {CHECKS_BUDGET_SECONDS} s for all "
                "checks. Is the stack stuck? Or push with SKIP_PREPUSH=1 if you mean to."
            )
        if result.returncode != 0:
            output = f"{result.stdout}{result.stderr}".strip()
            return f"`{check.label}` failed, so the push would carry it:\n{output[-3000:]}"

    receipt = {
        "fingerprint": tree_fingerprint(project.root),
        "checks": [check.label for check in checks],
    }
    project.state.mkdir(parents=True, exist_ok=True)
    (project.state / RECEIPT_NAME).write_text(json.dumps(receipt) + "\n")
    return None


def push_refusal(command: str, start: Path) -> str | None:
    """The push checks of each repository the line pushes; a receipt spares the git hook."""
    for push in git_calls(command, "push", start):
        if "SKIP_PREPUSH" in push.hatches:
            continue
        project = project_at(push.directory)
        if project is None or not project.config.push_checks:
            continue
        problem = run_checks(project)
        if problem is not None:
            return problem
    return None
