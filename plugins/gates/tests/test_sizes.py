import tempfile
import unittest
from pathlib import Path

from gates.config import Config, Project
from gates.sizes import size_problems

LIMIT = 1000


class PythonFileLength(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.project = Project(Path(scratch.name), Config(python_file_lines=LIMIT))

    def file_of(self, name: str, lines: int) -> str:
        (self.project.root / name).write_text("value = 1\n" * lines)
        return name

    def test_over_the_limit_is_refused(self) -> None:
        path = self.file_of("long.py", LIMIT + 1)
        self.assertEqual(len(size_problems(self.project, [path])), 1)

    def test_at_the_limit_is_allowed(self) -> None:
        path = self.file_of("full.py", LIMIT)
        self.assertEqual(size_problems(self.project, [path]), [])

    def test_a_file_that_is_not_python_is_ignored(self) -> None:
        path = self.file_of("long.ts", LIMIT + 1)
        self.assertEqual(size_problems(self.project, [path]), [])

    def test_no_limit_declared_checks_nothing(self) -> None:
        path = self.file_of("long.py", LIMIT + 1)
        self.assertEqual(size_problems(self.project._replace(config=Config()), [path]), [])
