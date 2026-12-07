"""Each repository's own rules, read from `.claude/workflow/gates.json`.

A repository without that file is not checked at all: every rule is something
a project chose, at install time, knowing what it refuses. A file that cannot
be read refuses instead, so that a typo never turns a gate off in silence.
"""

import json
import subprocess
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any, NamedTuple

CONFIG_FILE = Path(".claude") / "workflow" / "gates.json"
STATE_DIR = Path(".claude") / "workflow" / "state"


class ConfigError(Exception):
    """A gates.json that cannot be read, named with what is wrong in it."""


class Check(NamedTuple):
    """A command a push must pass, in a compose service or on the host."""

    label: str
    run: tuple[str, ...]
    service: str | None = None
    if_service_down: str = "refuse"


class Formatter(NamedTuple):
    """A command run on each written file matching `files`; `{path}` is its repo path."""

    files: tuple[str, ...]
    run: tuple[str, ...]
    service: str | None = None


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
    forbid_blind_kill: bool = False
    push_checks: tuple[Check, ...] = ()
    checklist: tuple[Step, ...] = ()
    e2e: E2E | None = None
    format_on_edit: tuple[Formatter, ...] = ()
    comment_block_lines: int | None = None
    python_file_lines: int | None = None
    generated: tuple[str, ...] = ()


class Rule(NamedTuple):
    """What one gates.json key turns on, said the way an install would explain it."""

    key: str
    refuses: str
    example: str
    hatch: str | None = None


class Project(NamedTuple):
    """A repository that declares rules: its root, and the rules."""

    root: Path
    config: Config

    @property
    def state(self) -> Path:
        return self.root / STATE_DIR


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
FORMATTER = record(Formatter, {"files": listing(text), "run": listing(text), "service": text})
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
        "forbid_blind_kill": flag,
        "push_checks": listing(CHECK),
        "checklist": listing(STEP),
        "e2e": E2E_RUN,
        "format_on_edit": listing(FORMATTER),
        "comment_block_lines": count,
        "python_file_lines": count,
        "generated": listing(text),
    },
)


def parse_config(raw: object) -> Config:
    config: Config = CONFIG(raw, "gates.json")
    if config.fresh_base and config.protected_branch is None:
        raise ConfigError("`fresh_base` compares with `origin/<protected_branch>`: set that too.")
    return config


@cache
def load_config(root: Path) -> Config | None:
    """The rules `root` declares, or None when it declares none."""
    path = root / CONFIG_FILE
    if not path.exists():
        return None
    try:
        return parse_config(json.loads(path.read_text()))
    except (OSError, ValueError, ConfigError) as error:
        raise ConfigError(f"{path} cannot be used: {error}") from error


@cache
def toplevel(directory: Path) -> Path | None:
    """The root of the repository holding `directory`, or None outside one."""
    result = subprocess.run(
        ["git", "-C", str(directory), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
    )
    return Path(result.stdout.strip()) if result.returncode == 0 else None


def project_at(directory: Path | None) -> Project | None:
    """The repository holding `directory`, when it declares rules."""
    root = None if directory is None else toplevel(directory)
    config = None if root is None else load_config(root)
    return None if root is None or config is None else Project(root, config)
