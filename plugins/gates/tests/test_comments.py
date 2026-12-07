import unittest

from gates.comments import comment_style, long_comments
from gates.config import Config

from tests.support import ruled_repository, run_gate

LIMIT = 3
GENERATED = Config(generated=("frontend/src/types/api/",))

HASHES = "\n".join(f"# line {number}" for number in range(1, 5))
SLASHES = "\n".join(f"// line {number}" for number in range(1, 5))

# (label, text, style, the (first line, length) blocks expected)
BLOCK_CASES: list[tuple[str, str, str, list[tuple[int, int]]]] = [
    ("four # lines", f"x = 1\n{HASHES}\ny = 2", "#", [(2, 4)]),
    ("three # lines", "\n".join(HASHES.splitlines()[:3]), "#", []),
    ("a blank line splits a block", "# a\n# b\n\n# c\n# d", "#", []),
    (
        "a trailing comment is not a block",
        "a = 1  # x\nb = 2  # y\nc = 3  # z\nd = 4  # w",
        "#",
        [],
    ),
    ("shebang and directives", "#!/bin/sh\n# shellcheck disable=SC1\n# a\n# b\n# c", "#", []),
    ("four // lines", SLASHES, "//", [(1, 4)]),
    ("a four-line /* */", "/* a\n b\n c\n*/\nconst x = 1", "//", [(1, 4)]),
    ("a three-line JSX comment", "<div>\n{/* a\n b\n c */}\n</div>", "//", []),
    ("a five-line JSX comment", "{/* a\n b\n c\n d\n*/}", "//", [(1, 5)]),
    ("JSDoc", "/** a\n * b\n * c\n * d\n */\nfunction f() {}", "//", []),
    ("oxlint directive", "// oxlint-disable-next-line\n// a\n// b\n// c", "//", []),
    ("a directive inside a block", "# a\n# b\n# noqa: E501\n# c\n# d", "#", [(1, 4)]),
    ("prose that starts like a directive", "# type: of thing\n# a\n# b\n# c", "#", [(1, 4)]),
    ("a block a directive opens", "/* eslint-disable\n a\n b\n c\n*/", "//", [(1, 5)]),
    ("a block opened after another closes", "/* a */ /* b\n c\n d\n e */", "//", [(1, 4)]),
    ("/** in CSS is no JSDoc", "/** a\n b\n c\n d\n */\n.x {}", "/*", [(1, 5)]),
    ("// in CSS is no comment", "// a\n// b\n// c\n// d", "/*", []),
]

STYLES: dict[str, str | None] = {
    "backend/src/app/main.py": "#",
    "scripts/e2e-test.sh": "#",
    "frontend/src/App.css": "/*",
    "frontend/src/App.tsx": "//",
    "frontend/src/types/api/types.gen.ts": None,
    ".githooks/pre-push": None,
    "README.md": None,
}


class Comments(unittest.TestCase):
    def test_blocks(self) -> None:
        for label, text, style, expected in BLOCK_CASES:
            with self.subTest(label):
                self.assertEqual(long_comments(text, style, LIMIT), expected)

    def test_style_by_path(self) -> None:
        for path, expected in STYLES.items():
            with self.subTest(path):
                self.assertEqual(comment_style(path, GENERATED), expected)

    def test_a_bad_path_is_refused_not_passed(self) -> None:
        repo = ruled_repository(self)
        for argument in ["/nonexistent/x.py", "src/mian.py"]:
            with self.subTest(argument):
                self.assertNotEqual(run_gate("comments", argument, cwd=repo).returncode, 0)
