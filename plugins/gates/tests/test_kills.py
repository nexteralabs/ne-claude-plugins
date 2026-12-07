import unittest

from tests.support import denied, ruled_repository

# (label, command, should be refused)
CASES: list[tuple[str, str, bool]] = [
    ("pkill by pattern", 'pkill -f "fastapi dev src/app/main.py"', True),
    ("pkill bare name", "pkill vite", True),
    ("killall", "killall node", True),
    ("pkill after a separator", "sleep 1; pkill -f uvicorn", True),
    ("sudo pkill", "sudo pkill -f postgres", True),
    ("kill what a substitution found", "kill $(lsof -ti tcp:8001)", True),
    ("kill what pgrep found, backticks", "kill -9 `pgrep -f vite`", True),
    ("the same thing down a pipe", "pgrep -f vite | xargs kill", True),
    ("xargs with flags", "ps aux | grep vite | awk '{print $2}' | xargs -r kill -9", True),
    ("kill a PID you recorded", "kill 48213", False),
    ("kill a PID from a variable", "kill $SERVER_PID", False),
    ("the escape hatch works", 'ALLOW_BLIND_KILL=1 pkill -f "my own server"', False),
    ("grepping for the word", 'grep -rn "pkill" scripts/', False),
    ("listing processes", "ps aux | grep vite | grep -v grep", False),
    ("a filename that contains it", "cat notes/pkill-postmortem.md", False),
]


class Kills(unittest.TestCase):
    def test_commands(self) -> None:
        repo = ruled_repository(self)
        for label, command, should_deny in CASES:
            with self.subTest(label):
                self.assertEqual(denied(command, repo), should_deny)
