# intake

Turn a feature idea or a change request into a clear, approved spec and a ticket. It settles what is wanted and why; it also settles the technical approach when the work is built in the same session. It writes no code.

## When it applies

Claude loads the `intake` skill when someone wants a new feature, wants to change how an application behaves, proposes an improvement or a refactor, or asks how something should be designed. Bug reports and questions are not for it.

A small, clear request gets a short spec to confirm, not a full round of questions.

## What it does

1. **Understands** the need behind the request, from the documentation, the existing tickets, and the code when the work is built in the same session.
2. **Challenges** it: is it worth doing, does it already exist, is there a simpler version?
3. **Clarifies** in rounds of numbered questions, each with its choices and a recommended answer.
4. **Compares the options** when there is a real choice, including the technical approach when the work is built in the same session.
5. **Writes the spec** and revises it until it is approved.
6. **Files the ticket**.

At every step it prefers removing, simplifying or extending what exists to adding something new.

## Installation

```
/plugin install intake@ne-claude-plugins
```

## Usage

```
I want users to be able to export their reports
We should change how notifications are grouped
Here is an improvement I propose: ...
```

The ticket is created with whatever ticketing tool the session has. Without one, the skill gives the spec ready to paste.

A headless agent loads it with `claude --plugin-dir plugins/intake`; it needs the `Skill` tool.
