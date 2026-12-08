import json
import tempfile
import unittest
from pathlib import Path

from tests.support import (
    BIG,
    FOOTER,
    TRAILER,
    ask,
    declare_rules,
    denied,
    feature_branch_clone,
    git,
    refusal,
    run_gate,
    staged_verdict,
)

HEREDOC = "git commit -m \"$(cat <<'EOF'\n{subject}\n\nWhy it changed.\nEOF\n)\""
SUBJECT_THEN_HEREDOC = 'git commit -m "fix(x): y" -m "$(cat <<\'EOF\'\nWhy it changed.\nEOF\n)"'
COMMIT = 'git commit -m "fix(x): y"'

# (label, command, should be refused), run on a feature branch.
TEXT_CASES: list[tuple[str, str, bool]] = [
    ("commit carrying the trailer", f'git commit -m "fix(x): y\n\n{TRAILER}"', True),
    ("clean commit", 'git commit -m "fix(tags): keep the draft"', False),
    ("staged, then committed", f'git add -A && git commit -m "feat(x): y\n\n{TRAILER}"', True),
    ("escape hatch prefix", f'ALLOW_MAIN_COMMIT=1 git commit -m "fix(x): y\n\n{TRAILER}"', True),
    ("git -C elsewhere", f'git -C backend commit -m "fix(x): y\n\n{TRAILER}"', True),
    ("PR body with the footer", f'gh pr create --title "fix(x): y" --body "a\n\n{FOOTER}"', True),
    ("PR title not conventional", 'gh pr create --title "Fix the tag bug" --body "a"', True),
    ("gh pr edit needs no checklist", 'gh pr edit 7 --body "a"', False),
    ("a command that only mentions the words", f'echo "git commit {TRAILER}" > /tmp/note', False),
    ("unrelated command", "ls -la", False),
    ("a subject that is not conventional", 'git commit -m "Fixed the bug"', True),
    ("an upper-case summary", 'git commit -m "fix(tags): Keep the draft"', True),
    ("a heredoc message", HEREDOC.format(subject="fix(tags): keep the draft"), False),
    ("a heredoc message, not conventional", HEREDOC.format(subject="Fixed it"), True),
    ("several -m, the first is the subject", 'git commit -m "fix(x): y" -m "Body."', False),
    ("several -m, a bad subject", 'git commit -m "Bad" -m "fix(x): y"', True),
    ("-am with a bad subject", 'git commit -am "Bad subject"', True),
    ("--message=", 'git commit --message="fix(x): y"', False),
    ("a message from a file is not read", "git commit -F message.txt", False),
    ("amend without a new message", "git commit --amend --no-edit", False),
    ("a message that starts with <", 'git commit -m "<wip> fix(x): y"', True),
    ("-m, then a heredoc body", SUBJECT_THEN_HEREDOC, False),
    ("--squash writes its own subject", 'git commit --squash=HEAD -m "more"', False),
]

# (label, command, should be refused), run on main.
MAIN_CASES: list[tuple[str, str, bool]] = [
    ("a commit on main", COMMIT, True),
    ("the escape hatch", f"ALLOW_MAIN_COMMIT=1 {COMMIT}", False),
    ("a branch first, on the same line", f"git switch -c feat/y && {COMMIT}", False),
    ("the hatch in another command", f"echo ALLOW_MAIN_COMMIT=1; {COMMIT}", True),
    ("an existing branch first", f"git switch feat/x && {COMMIT}", False),
    ("a branch first, base hatch", f"ALLOW_STALE_BASE=1 git switch -c feat/y && {COMMIT}", False),
    ("a branch only after the commit", f"{COMMIT} && git switch -c feat/z", True),
    ("restoring a file first", f"git checkout -- first && {COMMIT}", True),
]

# (label, file name, content, command, should be refused), the file left in the working tree.
CONTENT_CASES: list[tuple[str, str, bytes, str, bool]] = [
    ("a big file, added on the line", "photo.bin", BIG, f"git add -A && {COMMIT}", True),
    ("a big untracked file, -a", "photo.bin", BIG, "git commit -a -m 'fix(x): y'", False),
    ("a big file left untracked", "photo.bin", BIG, COMMIT, False),
    (
        "a big file, the escape hatch",
        "photo.bin",
        BIG,
        f"git add -A && ALLOW_LARGE_FILE=1 {COMMIT}",
        False,
    ),
    ("a big file the add does not name", "photo.bin", BIG, f"git add first && {COMMIT}", False),
]

# (label, staged files, environment, should be refused), through the git hook.
STAGED_CASES: list[tuple[str, dict[str, bytes], dict[str, str], bool]] = [
    ("a small text file", {"a.txt": b"hello"}, {}, False),
    ("a file over 512 KB", {"photo.bin": BIG}, {}, True),
    (
        "a file over 512 KB with the escape hatch",
        {"photo.bin": BIG},
        {"ALLOW_LARGE_FILE": "1"},
        False,
    ),
]


class ThrowawayRepository(unittest.TestCase):
    def repository(self) -> Path:
        """A fresh clone on a feature branch, removed after the test."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return feature_branch_clone(Path(directory.name))


class CommitAndPullRequestText(ThrowawayRepository):
    def test_commands(self) -> None:
        repo = self.repository()
        (repo / "backend").mkdir()  # where `git -C backend` runs
        for label, command, should_deny in TEXT_CASES:
            with self.subTest(label):
                self.assertEqual(denied(command, repo), should_deny)

    def test_a_refused_message_points_at_the_ship_skill(self) -> None:
        self.assertIn("`ship` skill", refusal('git commit -m "Fixed the bug"', self.repository()))

    def test_breaking_title_with_its_footer_in_the_body(self) -> None:
        """Checking the title alone would make a `!` title impossible to open."""
        verdict = ask(
            'gh pr create --title "feat(api)!: drop the platform toggle" '
            '--body "why\n\nBREAKING CHANGE: older posts keep both platforms"'
        )
        self.assertFalse("BREAKING CHANGE" in verdict and "footer" in verdict)


class MainCommit(ThrowawayRepository):
    def test_commands(self) -> None:
        repo = self.repository()
        git(repo, "switch", "-q", "main")
        for label, command, should_deny in MAIN_CASES:
            with self.subTest(label):
                self.assertEqual(denied(command, repo), should_deny)

    def test_the_first_commit_of_a_new_repository(self) -> None:
        """Before any commit, HEAD names a branch that does not exist yet."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        repo = Path(directory.name).resolve()
        git(None, "init", "-q", "-b", "main", str(repo))
        declare_rules(repo)
        self.assertTrue(denied(COMMIT, repo))


class CommitContent(ThrowawayRepository):
    def test_commands(self) -> None:
        for label, name, content, command, should_deny in CONTENT_CASES:
            with self.subTest(label):
                repo = self.repository()
                (repo / name).write_bytes(content)
                self.assertEqual(denied(command, repo), should_deny)

    def test_a_big_file_already_staged(self) -> None:
        repo = self.repository()
        (repo / "photo.bin").write_bytes(BIG)
        git(repo, "add", "photo.bin")
        self.assertTrue(denied(COMMIT, repo))

    def test_the_copy_about_to_be_staged_wins_over_the_staged_one(self) -> None:
        for command in ["git commit -am 'fix(x): y'", f"git add -A && {COMMIT}"]:
            with self.subTest(command):
                repo = self.repository()
                (repo / "first").write_text("harmless")
                git(repo, "add", "first")
                (repo / "first").write_bytes(BIG)
                self.assertTrue(denied(command, repo))

    def test_an_unreadable_file_does_not_break_the_hook(self) -> None:
        repo = self.repository()
        locked = repo / "locked.txt"
        locked.write_text("secret")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o644)
        payload = json.dumps(
            {"tool_name": "Bash", "tool_input": {"command": f"git add -A && {COMMIT}"}}
        )
        self.assertEqual(run_gate("pretooluse", stdin=payload, cwd=repo).returncode, 0)


class StagedContent(unittest.TestCase):
    def test_staged_files(self) -> None:
        for label, files, env, should_refuse in STAGED_CASES:
            with self.subTest(label):
                self.assertEqual(staged_verdict(files, env) != 0, should_refuse)
