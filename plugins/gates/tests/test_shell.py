import tempfile
import unittest
from pathlib import Path

from gates.shell import command_words, git_calls, hatches, located_commands

# (label, command with {root} for the scratch tree, where each command runs:
# a directory under {root}, "~" for home, None when it cannot be told)
DIRECTORY_CASES: list[tuple[str, str, list[str | None]]] = [
    ("no cd", "git status", ["session"]),
    ("a relative cd", "cd ../other && git commit", ["session", "other"]),
    ("an absolute cd", "cd {root}/other; git push", ["session", "other"]),
    ("cd home", "cd && git status", ["session", "~"]),
    ("cd with a flag", "cd -P {root}/other && ls", ["session", "other"]),
    ("cd $VAR", 'cd "$REPO" && git commit', ["session", None]),
    ("cd -", "cd - && git commit", ["session", None]),
    ("a glob", "cd oth* && ls", ["session", None]),
    ("a directory that does not exist", "cd missing; git commit", ["session", None]),
    (
        "an absolute cd after an unknown one",
        "cd $X && cd {root}/other && ls",
        ["session", None, "other"],
    ),
    ("two cds add up", "cd a && cd b && ls", ["session", "session/a", "session/a/b"]),
    (
        "a cd inside a subshell ends with it",
        "(cd ../other && ls); git commit",
        ["session", "other", "session"],
    ),
    (
        "a nested subshell",
        "(cd a && (cd b) && ls); ls",
        ["session", "session/a", "session/a", "session"],
    ),
    ("popd returns to pushd", "pushd ../other; popd; git commit", ["session", "other", "session"]),
]


class Tree(unittest.TestCase):
    """A scratch tree: {root}/session/a/b and {root}/other."""

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        (self.root / "session" / "a" / "b").mkdir(parents=True)
        (self.root / "other").mkdir()
        self.start = self.root / "session"

    def place(self, name: str | None) -> Path | None:
        if name is None:
            return None
        return Path.home() if name == "~" else self.root / name

    def test_each_command_runs_where_the_cds_before_it_lead(self) -> None:
        for label, command, expected in DIRECTORY_CASES:
            with self.subTest(label):
                located = located_commands(command.format(root=self.root), self.start)
                self.assertEqual(
                    [entry.directory for entry in located], [self.place(name) for name in expected]
                )

    def test_git_options_that_name_another_repository(self) -> None:
        other = self.root / "other"
        for command, expected in [
            ("git -C ../other commit -m x", other),
            ("cd ../other && git -C ../session/a commit -m x", self.root / "session" / "a"),
            (f"git --git-dir={other}/.git --work-tree={other} commit -m x", other),
            (f"git --work-tree {other} commit -m x", other),
            (f"git --git-dir {other}/.git commit -m x", other),
            ("git --git-dir=$GIT commit -m x", None),
        ]:
            with self.subTest(command):
                calls = git_calls(command, "commit", self.start)
                self.assertEqual([call.directory for call in calls], [expected])


# (label, command, its words once redirections are dropped)
REDIRECTION_CASES: list[tuple[str, str, list[list[str]]]] = [
    ("2>&1", "git switch -c x 2>&1 | tail -1", [["git", "switch", "-c", "x"], ["tail", "-1"]]),
    ("> file", "git switch -c x > /tmp/out", [["git", "switch", "-c", "x"]]),
    ("glued", "git switch -c x 2>/dev/null", [["git", "switch", "-c", "x"]]),
    ("&>", "git switch -c x &>/dev/null", [["git", "switch", "-c", "x"]]),
    (">>", "git log >> out.txt", [["git", "log"]]),
    ("background &", "sleep 1 & git status", [["sleep", "1"], ["git", "status"]]),
    ("quoted >", 'git commit -m "a > b"', [["git", "commit", "-m", "a > b"]]),
    (
        "a quoted word that starts with <",
        'git commit -m "<wip> x"',
        [["git", "commit", "-m", "<wip> x"]],
    ),
]

# (label, words, hatch names, the command without them)
HATCH_CASES: list[tuple[str, list[str], set[str], list[str]]] = [
    ("a hatch", ["ALLOW_X=1", "git", "push"], {"ALLOW_X"}, ["git", "push"]),
    ("behind env", ["env", "ALLOW_X=1", "git"], {"ALLOW_X"}, ["git"]),
    ("an assignment that is no hatch", ["FOO=bar", "git"], set(), ["git"]),
    ("after the command", ["git", "push", "ALLOW_X=1"], set(), ["git", "push", "ALLOW_X=1"]),
]


class Shell(unittest.TestCase):
    def test_redirections_are_not_words(self) -> None:
        for label, command, expected in REDIRECTION_CASES:
            with self.subTest(label):
                self.assertEqual(command_words(command), expected)

    def test_hatches(self) -> None:
        for label, words, names, rest in HATCH_CASES:
            with self.subTest(label):
                self.assertEqual(hatches(words), (names, rest))

    def test_git_calls_read_each_command_on_the_line(self) -> None:
        start = Path("/work")
        calls = git_calls("echo SKIP_PREPUSH=1; SKIP_X=1 git -C repo push origin", "push", start)
        self.assertEqual(
            [(call.hatches, call.directory, call.arguments) for call in calls],
            [({"SKIP_X"}, start / "repo", ["origin"])],
        )
