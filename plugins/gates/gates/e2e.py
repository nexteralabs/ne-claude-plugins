"""The e2e receipt, and whether it covers the branch's latest change."""

import json
import subprocess
import sys
import time
from pathlib import Path

from .common import current_branch, files_changed_on_branch
from .config import Project, Rule, project_at

RECEIPT_NAME = "e2e-result.json"

RULES = [
    Rule(
        "e2e",
        "gh pr create on a branch that changes covered code, without a green e2e run "
        "recorded on this branch after that change. A run where every test skipped "
        "does not count.",
        "gh pr create after editing covered code  -> refused until the e2e script passes",
    ),
]


def newest_relevant_change(project: Project) -> float:
    """When a file the e2e run covers was last written, as an epoch timestamp.

    Modification time rather than the commit sha: the ordinary sequence is run
    the tests, then commit, then open the PR, and keying on the sha would
    invalidate a perfectly good run the moment it was committed.
    """
    e2e = project.config.e2e
    base = project.config.protected_branch or "main"
    newest = 0.0
    for path in files_changed_on_branch(project.root, base):
        if e2e is None or not path.startswith(e2e.covers):
            continue
        absolute = project.root / path
        if absolute.exists():
            newest = max(newest, absolute.stat().st_mtime)
    return newest


def run_instructions(project: Project) -> str:
    e2e = project.config.e2e
    if e2e is None:
        return ""
    if e2e.stack is None:
        return f"  {e2e.run}"
    return f"  {e2e.stack}   (in one terminal)\n  {e2e.run}    (in another)"


def e2e_problems(project: Project) -> list[str]:
    """Whether a green e2e run stands behind the change this branch carries."""
    touched = newest_relevant_change(project)
    if touched == 0.0:
        return []

    receipt_path = project.state / RECEIPT_NAME
    if not receipt_path.exists():
        return [
            "This branch changes code the e2e suite covers, and there is no "
            f"record of that suite passing.\n{run_instructions(project)}"
        ]

    receipt = json.loads(receipt_path.read_text())
    branch = current_branch(project.root)
    problems: list[str] = []

    if receipt.get("branch") != branch:
        problems.append(
            f"The last e2e run was on {receipt.get('branch')!r}, not "
            f"{branch!r}. Run it here:\n{run_instructions(project)}"
        )
    if receipt.get("status") != "passed":
        problems.append(
            f"The last e2e run was {receipt.get('status')!r} "
            f"({receipt.get('passed', 0)} passed, {receipt.get('failed', 0)} failed, "
            f"{receipt.get('skipped', 0)} skipped). Fix it and run it again."
        )
    elif receipt.get("finished_at", 0) < touched:
        problems.append(
            "The e2e suite last passed before the newest change to the code it "
            f"covers. Run it again:\n{run_instructions(project)}"
        )
    return problems


def cmd_e2e_receipt(argv: list[str]) -> int:
    """Record what a pytest run actually did. Called by the repository's e2e script.

    Reads pytest's own junit report rather than its exit code: a run where
    every test skipped itself because the stack was down also exits 0, and
    "passed" has to mean tests ran and went green.
    """
    import xml.etree.ElementTree as ElementTree

    project = project_at(Path.cwd())
    if project is None or project.config.e2e is None:
        print("This repository declares no e2e run.", file=sys.stderr)
        return 1

    report_path, exit_code = Path(argv[0]), int(argv[1])
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    if report_path.exists():
        for suite in ElementTree.parse(report_path).iter("testsuite"):
            for key in counts:
                counts[key] += int(suite.get(key, 0))

    passed = counts["tests"] - counts["failures"] - counts["errors"] - counts["skipped"]
    green = exit_code == 0 and counts["failures"] == 0 and counts["errors"] == 0 and passed > 0

    receipt_path = project.state / RECEIPT_NAME
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(
        json.dumps(
            {
                "status": "passed" if green else "not passed",
                "branch": current_branch(project.root),
                "commit": subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    capture_output=True,
                    text=True,
                    cwd=project.root,
                ).stdout.strip(),
                "passed": passed,
                "failed": counts["failures"] + counts["errors"],
                "skipped": counts["skipped"],
                "finished_at": time.time(),
            },
            indent=2,
        )
        + "\n"
    )
    verdict = "passed" if green else "NOT passed"
    print(f"e2e receipt: {verdict} ({passed} passed, {counts['skipped']} skipped)")
    return 0
