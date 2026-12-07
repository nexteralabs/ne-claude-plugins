"""Each person's rules, per repository, read from their own file, never from the repository.

The file is `~/.claude/gates.json`, or wherever `GATES_CONFIG` points, and holds one
section per repository, keyed by its path:

    {"repositories": {"~/Projects/app": {"protected_branch": "main"}}}

A repository without a section is not checked at all: every rule is something
a person chose, knowing what it refuses. A section that cannot be read refuses
instead, so that a typo never turns a gate off in silence.
"""

import hashlib
import json
import os
import subprocess
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any, NamedTuple

DEFAULT_FILE = Path("~") / ".claude" / "gates.json"


class ConfigError(Exception):
    """A gates.json that cannot be read, named with what is wrong in it."""


class Check(NamedTuple):
    """A command a push must pass, in a compose service or on the host."""

    label: str
    run: tuple[str, ...]
    service: str | None = None
    if_service_down: str = "refuse"


class Step(NamedTuple):
    name: str
    description: str


class E2E(NamedTuple):
    """The paths an e2e run covers, and the scripts that start and record it."""

    covers: tuple[str, ...]
    run: str
    stack: str | None = None


class Config(NamedTuple):
    """Every rule is off unless the file turns it on."""

    protected_branch: str | None = None
    fresh_base: bool = False
    commit_types: tuple[str, ...] = ()
    conventions: str | None = None
    forbid_attribution: bool = False
    max_file_kb: int | None = None
    push_checks: tuple[Check, ...] = ()
    checklist: tuple[Step, ...] = ()
    e2e: E2E | None = None


class Rule(NamedTuple):
    """What one gates.json key turns on, said the way an install would explain it."""

    key: str
    refuses: str
    example: str
    hatch: str | None = None


class Project(NamedTuple):
    """A repository with a section: its root, the rules, and the path the section names."""

    root: Path
    config: Config
    declared: Path | None = None

    @property
    def state(self) -> Path:
        """Where the gates keep their notes on it: beside the personal file, never inside it."""
        named = self.declared or self.root
        digest = hashlib.sha256(str(named).encode()).hexdigest()[:8]
        return personal_file().parent / "gates" / "state" / f"{named.name}-{digest}"


Converter = Callable[[Any, str], Any]


def text(value: object, where: str) -> str:
    if isinstance(value, str) and value:
        return value
    raise ConfigError(f"`{where}` must be a non-empty string.")


def flag(value: object, where: str) -> bool:
    if isinstance(value, bool):
        return value
    raise ConfigError(f"`{where}` must be true or false.")


def count(value: object, where: str) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    raise ConfigError(f"`{where}` must be a whole number above 0.")


def listing(item: Converter) -> Converter:
    def convert(value: object, where: str) -> tuple[Any, ...]:
        if not isinstance(value, list) or not value:
            raise ConfigError(f"`{where}` must be a non-empty list.")
        return tuple(item(element, f"{where}[{index}]") for index, element in enumerate(value))

    return convert


def one_of(*choices: str) -> Converter:
    def convert(value: object, where: str) -> str:
        if value in choices:
            return str(value)
        raise ConfigError(f"`{where}` must be one of: {', '.join(choices)}.")

    return convert


def record(kind: type, fields: dict[str, Converter]) -> Converter:
    """An object whose keys are exactly some of `kind`'s fields, the required ones included."""

    def convert(value: object, where: str) -> Any:
        if not isinstance(value, dict):
            raise ConfigError(f"`{where}` must be an object.")
        unknown = sorted(set(value) - set(fields))
        if unknown:
            raise ConfigError(
                f"`{where}` has unknown keys: {', '.join(unknown)}. Known: {', '.join(fields)}."
            )
        missing = [
            name for name in fields if name not in value and name not in kind._field_defaults
        ]
        if missing:
            raise ConfigError(f"`{where}` lacks: {', '.join(missing)}.")
        return kind(**{name: fields[name](item, f"{where}.{name}") for name, item in value.items()})

    return convert


CHECK = record(
    Check,
    {
        "label": text,
        "run": listing(text),
        "service": text,
        "if_service_down": one_of("refuse", "skip"),
    },
)
STEP = record(Step, {"name": text, "description": text})
E2E_RUN = record(E2E, {"covers": listing(text), "run": text, "stack": text})

CONFIG = record(
    Config,
    {
        "protected_branch": text,
        "fresh_base": flag,
        "commit_types": listing(text),
        "conventions": text,
        "forbid_attribution": flag,
        "max_file_kb": count,
        "push_checks": listing(CHECK),
        "checklist": listing(STEP),
        "e2e": E2E_RUN,
    },
)


def parse_config(raw: object, where: str = "gates.json") -> Config:
    config: Config = CONFIG(raw, where)
    if config.fresh_base and config.protected_branch is None:
        raise ConfigError(
            f"`{where}.fresh_base` compares with `origin/<protected_branch>`: set that too."
        )
    return config


def personal_file() -> Path:
    return Path(os.environ.get("GATES_CONFIG") or DEFAULT_FILE).expanduser()


def sections() -> dict[Path, tuple[str, object]]:
    """Every section of the personal file, by the repository path it names, still unparsed.

    Unparsed so that a mistake in one repository's section refuses there, not everywhere.
    """
    path = personal_file()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text())
        if not isinstance(raw, dict) or set(raw) != {"repositories"}:
            raise ConfigError('the file must be {"repositories": {"<path>": {...}}}.')
        if not isinstance(raw["repositories"], dict):
            raise ConfigError("`repositories` must be an object.")
        found: dict[Path, tuple[str, object]] = {}
        for key, section in raw["repositories"].items():
            named = Path(key).expanduser()
            if not named.is_absolute():
                raise ConfigError(f"`{key}` must be an absolute path or start with `~`.")
            found[named.resolve()] = (key, section)
        return found
    except (OSError, ValueError, ConfigError) as error:
        raise ConfigError(f"{path} cannot be used: {error}") from error


def load_config(root: Path) -> Config | None:
    """The rules the personal file declares for `root`, or None when it declares none."""
    found = sections().get(root.resolve())
    if found is None:
        return None
    key, section = found
    try:
        return parse_config(section, f"repositories[{key!r}]")
    except ConfigError as error:
        raise ConfigError(f"{personal_file()} cannot be used: {error}") from error


@cache
def git_path(directory: Path, *arguments: str) -> Path | None:
    result = subprocess.run(
        ["git", "-C", str(directory), "rev-parse", "--path-format=absolute", *arguments],
        capture_output=True,
        text=True,
    )
    return Path(result.stdout.strip()) if result.returncode == 0 else None


def toplevel(directory: Path) -> Path | None:
    """The root of the repository holding `directory`, or None outside one."""
    return git_path(directory, "--show-toplevel")


def main_checkout(directory: Path) -> Path | None:
    """The repository's main checkout, which a linked worktree's section is written under."""
    common = git_path(directory, "--git-common-dir")
    return common.parent if common is not None and common.name == ".git" else None


def project_at(directory: Path | None) -> Project | None:
    """The repository holding `directory`, when the personal file has a section for it.

    A linked worktree follows its main checkout's section, so a `git worktree add`
    elsewhere on disk is not a way out of the rules.
    """
    root = None if directory is None else toplevel(directory)
    if root is None:
        return None
    for declared in dict.fromkeys(filter(None, [root, main_checkout(root)])):
        config = load_config(declared)
        if config is not None:
            return Project(root, config, declared.resolve())
    return None
