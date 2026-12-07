"""A branch has to start from a main that contains origin/main.

Everything here runs against throwaway repositories, so the verdicts never
depend on the state of this one.
"""

import tempfile
import unittest
from pathlib import Path

from tests.support import commit_file, git, refusal, stale_main_clones

# Data, not commands: a quoted commit body and a heredoc.
QUOTED_BODY = "git commit -m \"$(cat <<'EOF'\nfix: x\ngit switch -c foo\nEOF\n)\""
HEREDOC = "cat <<'EOF' > notes.md\ngit switch -c foo\ngit branch bar baz\nEOF"

# (label, command, should be refused) while the local main is behind.
BEHIND: list[tuple[str, str, bool]] = [
    ("switch -c from a stale main", "git switch -c feat/x", True),
    ("checkout -b from a stale main", "git checkout -b feat/x", True),
    ("git branch <name> from a stale main", "git branch feat/x", True),
    ("with -C in front", "git -C . switch -c feat/x", True),
    ("after another command", "git status && git switch -c feat/x", True),
    ("an explicit stale start point", "git switch -c feat/x main", True),
    ("git branch <name> <stale start>", "git branch feat/x main", True),
    ("--create=<name>", "git switch --create=feat/x", True),
    ("checkout -B", "git checkout -B feat/x", True),
    ("a flag glued to its name", "git switch -cfeat/x", True),
    ("worktree add -b", "git worktree add -b feat/x ../wt", True),
    ("a global option first", "git --no-pager switch -c feat/x", True),
    ("behind env", "env FOO=1 git switch -c feat/x", True),
    ("in a subshell", "(git switch -c feat/x)", True),
    ("inside bash -c", "bash -c 'git switch -c feat/x'", True),
    ("output redirected", "git switch -c feat/x 2>&1 | tail -1", True),
    ("a start point on origin/main", "git switch -c feat/x origin/main", False),
    ("checkout -b on origin/main", "git checkout -b feat/x origin/main", False),
    ("worktree on origin/main", "git worktree add -b feat/x ../wt origin/main", False),
    ("redirected, on origin/main", "git switch -c feat/x origin/main > /dev/null", False),
    ("the escape hatch", "ALLOW_STALE_BASE=1 git switch -c feat/x", False),
    ("the hatch behind env", "env ALLOW_STALE_BASE=1 git switch -c feat/x", False),
    ("the hatch only in a comment", "git switch -c feat/x # ALLOW_STALE_BASE=1", True),
    ("the hatch in another command", "echo ALLOW_STALE_BASE=1; git switch -c feat/x", True),
    ("switching to an existing branch", "git switch main", False),
    ("deleting a branch", "git branch -d old", False),
    ("listing branches", "git branch", False),
    ("listing with a pattern", "git branch --list 'feat/*'", False),
    ("listing with --points-at", "git branch --points-at HEAD", False),
    ("listing with --format", "git branch --format '%(refname)'", False),
    ("restoring a file", "git checkout -- first", False),
    ("a command that only mentions it", 'echo "git switch -c feat/x"', False),
    ("a commit message that mentions it", 'git commit -m "docs: git switch -c"', False),
    ("a quoted heredoc body in a commit", QUOTED_BODY, False),
    ("a heredoc that writes a file", HEREDOC, False),
]


def stale_base_refused(command: str, cwd: Path) -> bool:
    """Refused for its base: other gates, such as no commit on main, may refuse it too."""
    return "origin" in refusal(command, cwd)


class StaleBase(unittest.TestCase):
    """One sequence: each step changes the repositories the next one reads."""

    def check(self, label: str, command: str, cwd: Path, should_deny: bool) -> None:
        with self.subTest(label):
            self.assertEqual(stale_base_refused(command, cwd), should_deny)

    def test_sequence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            developer, fresh = stale_main_clones(root)

            for label, command, should_deny in BEHIND:
                self.check(label, command, developer, should_deny)

            # The base checked is the `-C` repository's, not the current directory's.
            self.check(
                "-C a current repo from a stale one",
                f"git -C {fresh} switch -c x",
                developer,
                False,
            )
            self.check(
                "-C a stale repo from a current one", f"git -C {developer} switch -c x", fresh, True
            )

            git(developer, "pull", "-q", "--ff-only")
            self.check("switch -c from a current main", "git switch -c feat/x", developer, False)
            self.check(
                "redirected, from a current main",
                "git switch -c feat/x 2>&1 | tail -1",
                developer,
                False,
            )

            # A feature branch that main has moved past is as stale as an old main.
            git(developer, "switch", "-q", "-c", "older-feature")
            commit_file(root / "publisher", "third")
            git(root / "publisher", "push", "-q", "origin", "main")
            self.check("cut from a branch behind main", "git switch -c next", developer, True)
            git(developer, "switch", "-q", "main")

            # An unreachable origin cannot vouch for the base; offline work has the hatch.
            git(developer, "remote", "set-url", "origin", str(root / "missing.git"))
            self.check("origin unreachable", "git switch -c feat/x", developer, True)
            self.check(
                "origin unreachable, escape hatch",
                "ALLOW_STALE_BASE=1 git switch -c feat/x",
                developer,
                False,
            )
