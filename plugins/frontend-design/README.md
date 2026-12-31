# frontend-design

How a screen of a web app should look, inside the project's own visual system, and a look-and-finish review once it works in the browser. It does not decide what the screen does (its states, actions and words come first); it decides how it looks.

## When it applies

Claude loads the `frontend-design` skill when you build or reshape a page, a component or a dialog, and again once the screen works, before the UI tests.

## What it does

1. **Tells a tool screen from a showcase.** A back office or a dashboard wants familiar controls; a landing page wants one memorable idea.
2. **Works inside the existing visual system**: one job per colour, tokens rather than hex values, reuse before a new style. With no system yet, it proposes a small one for approval first.
3. **Refuses the habits of generated interfaces**: eyebrow labels, gradient text, a coloured bar down one side of a box, emoji as icons, "→" on buttons.
4. **Reviews the running screen** at 1280 and 390 px: real content, hierarchy, consistency, every interactive state, contrast a checker can miss, the narrow screen, the empty state.

## Installation

```
/plugin install frontend-design@ne-claude-plugins
```

## Usage

```
Build the settings page
Review the dashboard now that it works
```

## Origin

Adapted from Anthropic's `frontend-design` skill (`anthropics/skills`, Apache 2.0), with ideas from Impeccable (`pbakaus/impeccable`, Apache 2.0) rewritten, first for a project of David Bollinger's. The licence is in `skills/frontend-design/LICENSE.txt`.
