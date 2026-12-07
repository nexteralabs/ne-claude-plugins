"""Process kills aimed at what a search found rather than what was started."""

import re

from .common import INVOCATION
from .config import Rule

RULES = [
    Rule(
        "forbid_blind_kill",
        "pkill, killall, or kill fed by a search: they reach processes nobody here started.",
        "pkill -f uvicorn  -> refused; kill 48213 (a PID you recorded) passes",
        "ALLOW_BLIND_KILL=1",
    ),
]

# `pkill` and `killall` only take a pattern. `kill` is refused only when its PIDs
# come from a substitution or a pipe: what was just found, not what was started.
BLIND_KILL_CALL = re.compile(INVOCATION + r"(?:sudo\s+)?(?:pkill|killall)\b")
KILL_CALL = re.compile(INVOCATION + r"(?:sudo\s+)?kill\b(?P<args>[^;&|\n]*)")
XARGS_KILL_CALL = re.compile(r"\bxargs\s+(?:-\S+\s+)*(?:sudo\s+)?kill\b")
SUBSTITUTION_PATTERN = re.compile(r"\$\(|`")
ALLOW_BLIND_KILL = re.compile(r"\bALLOW_BLIND_KILL=1\b")


def kill_problem(command: str) -> str | None:
    """Why this command must not run, when it kills something it did not start.

    Deliberately narrow. It catches the blind shapes, not every way to kill the
    wrong process: `holders=$(lsof -ti tcp:8001)` on one line and `kill
    $holders` on the next still goes through, because by then the PID is in a
    variable and nothing here can tell a port you own from one you do not.
    """
    if ALLOW_BLIND_KILL.search(command):
        return None

    if BLIND_KILL_CALL.search(command):
        return (
            "`pkill` and `killall` match by pattern, so they reach every process "
            "that matches — including dev servers someone else is using. A backend "
            "killed this way while its frontend keeps serving looks exactly like "
            "lost data."
        )

    match = KILL_CALL.search(command)
    substituted = match is not None and SUBSTITUTION_PATTERN.search(match.group("args"))
    if substituted or XARGS_KILL_CALL.search(command):
        return (
            "This kills whatever the search found, not a process you started. "
            "A port or a name can belong to someone else's stack just as easily "
            "as to yours."
        )

    return None
