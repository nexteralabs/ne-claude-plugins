# Gates Plugin

A second check for the small things that keep slipping through when Claude commits or opens a PR: a commit on `main`, a title that is not a Conventional Commit, a `Co-Authored-By` line, a push with failing tests.

It is not a workflow (codesmith is) and not a code quality tool: it only refuses a git or `gh` command that breaks a rule you turned on, says why, and Claude fixes it itself.

## Install

```
/plugin install gates@ne-claude-plugins
```

Needs [uv](https://docs.astral.sh/uv/).

## Nothing is checked until you ask

The rules live in your own file, `~/.claude/gates.json` (or the path in `GATES_CONFIG`), never in the repository. One section per repository, keyed by its path:

```json
{
  "repositories": {
    "~/Projects/app": {
      "protected_branch": "main",
      "fresh_base": true,
      "commit_types": ["feat", "fix", "refactor", "docs", "test", "chore"],
      "forbid_attribution": true,
      "max_file_kb": 512,
      "push_checks": [{"label": "tests", "run": ["uv", "run", "pytest", "-m", "unit"]}]
    }
  }
}
```

A repository without a section is not checked. A linked worktree follows its main checkout's section. A section with a mistake refuses in that repository, with the error, so a typo never turns a rule off in silence.

## Rules

| Key | Refuses | Way out |
|---|---|---|
| `protected_branch` | a commit on that branch | `ALLOW_MAIN_COMMIT=1` |
| `fresh_base` | a new branch whose base lacks `origin/<protected_branch>` | `ALLOW_STALE_BASE=1` |
| `commit_types` | a commit message or PR title that is not a Conventional Commit of these types | |
| `forbid_attribution` | a `Co-Authored-By` trailer or a generated-with footer, in a commit or a PR body | |
| `max_file_kb` | a commit holding a file over this size | `ALLOW_LARGE_FILE=1` |
| `push_checks` | a push while one of these commands fails | `SKIP_PREPUSH=1` |
| `checklist` | `gh pr create` while a declared step is not marked done or n/a | |
| `e2e` | `gh pr create` on changed covered code without a green e2e run recorded after the change | |

The way out goes in front of the command: `ALLOW_MAIN_COMMIT=1 git commit -m "…"`. Each refusal names it.

Every command is judged by the repository it runs in: the session's directory, then each `cd` and `git -C` on the line.

To list every rule with an example, and whether it is on for the current repository, ask Claude to run `gate.py rules` from this plugin.

## How it works

A `PreToolUse` hook on `Bash` reads each command before it runs. It runs through [uv](https://docs.astral.sh/uv/) (`uv run --python '>=3.10'`), since macOS ships Python 3.9. Without uv the hook fails and Claude Code runs the command unchecked: the gates are off, nothing is blocked.

If they cannot read what Claude Code sends them, or if they crash, they refuse the command where you have a section and let it through elsewhere. `ALLOW_BROKEN_GATE=1 <command>` runs one unchecked; disabling the plugin for the project turns them off.

Push receipts and checklists are kept in `~/.claude/gates/state/`, never in the repository.

## Tests

```bash
uv run --no-project --python 3.10 python -m unittest discover -s plugins/gates/tests -t plugins/gates
```

## License

MIT
