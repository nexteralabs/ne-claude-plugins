---
name: frontend-design
description: How a screen of a web app should look, inside the project's own visual system, and a look-and-finish review once it runs. Use when building or reshaping any page, component or dialog - after its states and actions are known - and again once the screen works in the browser, before the UI tests.
license: Complete terms in LICENSE.txt
---

# Frontend design

Adapted from Anthropic's `frontend-design` skill
(`anthropics/skills`, Apache 2.0). The tool-screen guidance and the review pass
take ideas from Impeccable 4.13.19 (`pbakaus/impeccable`, commit `6df2226`,
Apache 2.0), rewritten here: nothing from Impeccable is installed or run.

## Where this sits

- **What the screen must do comes first**: its states (empty, loading, error,
  partial, full), its actions and its words. This skill decides how it looks. It
  does not repeat those checks.
- **Leave the mechanical accessibility rules to a tool.** If the project runs axe
  (or similar) in its UI tests, it checks contrast, labels and roles; this skill
  covers what such a tool cannot see. If nothing runs it, say so.
- **The person who owns the product judges the look.** This raises the floor;
  it does not replace their eye. When they react to a screen, their reaction wins
  over this list.

## First, which kind of screen

- **Tool screen**: the person is in the middle of a task: a back office, a
  dashboard, a settings page, an editor. Familiar beats original. A control that
  looks slightly unusual makes people hesitate, and hesitation is the failure
  here. Follow "Tool screens" below.
- **Showcase**: a landing page, a portfolio, a mockup for a client. The person is
  there to be persuaded or to look. Follow "Showcase screens" at the end.

## The project already has a visual world

Find it before drawing anything: the stylesheet or theme that defines colours,
type and spacing (CSS variables, a Tailwind config, a design-token file, a
component library's theme). Extend it; never redesign it in passing.

- **Read what each colour is for**, and keep to one job per colour: selection
  and the primary action, what waits on the user, what needs attention, what is
  done, a real failure.
- **Use the tokens.** A colour written as a hex value in a component is a missing
  token. A new colour needs a job none of the existing ones has; it goes in the
  token file, with that job written in the comment above it.
- **Reuse before writing.** Look for an existing class or component for the same
  role (a chip, a panel, a toolbar) before adding a new one. Two styles for the
  same thing is a bug.
- **No visual system yet?** Propose a small one first (a palette with one job per
  colour, one type family, a spacing scale) and have it approved before the
  first component.

## Tool screens

**Type**
- One family is right here. Hierarchy comes from weight and a small step in
  size, not from new faces.
- Keep to a fixed scale with small steps (about 1.125 to 1.2 between levels).
  Fluid, viewport-sized headings do not belong in a tool.
- Prose stays under about 75 characters a line. Tables and lists of data may run
  denser.
- Numbers that line up (counts, sizes, dates in a calendar) use tabular figures:
  `font-variant-numeric: tabular-nums`.

**Colour**
- Restrained. Colour marks a state, a selection or a category, never decoration.
- Never colour alone: a state also changes its word, icon or position.
- Secondary text on a coloured wash uses that wash's `-text` tone, not grey.

**Layout**
- Tight groups, clear separation between groups, more space above a heading than
  below it.
- The page's main task is obvious at a glance. Not everything gets the same
  weight.
- No grid of identical cards as the page's structure, and never a card inside a
  card.
- A dialog only when the task needs to interrupt or to hold focus (the crop
  dialog does). Otherwise, work in place.

**Controls**
- Standard controls look standard. A button looks like a button; a link looks
  like a link.
- Every interactive element has a styled hover, a visible `:focus-visible`, an
  active, a disabled and, where it waits on the server, a loading state.
- Nothing is reachable only by hover. Touch screens get the same actions
  (`@media (hover: none)`).

**Images**
- Reserve the image's box before it loads (`aspect-ratio` or width and height),
  so the page does not jump.
- Show the real ratio when the ratio is the point (crop, format check); crop
  thumbnails to one consistent shape everywhere else.
- Every image has `alt` text, or `alt=""` when the text beside it already says
  everything.

**Motion**
- Only in answer to an action (opening, expanding, confirming), short, and it
  shows what changed.
- No entrance animations on page load, no hover transitions on every card.
- Wrap any animation in `@media (prefers-reduced-motion: no-preference)`.

## Habits to refuse

These are the commonest signs of a generated interface. Each is a default, not a
choice; remove it unless the screen truly needs it.

- A small all-caps label above a heading, or all caps for labels at all.
- One word in a heading picked out in another colour, weight or italic.
- Numbered markers (01, 02, 03) on content that is not a sequence.
- Gradient text, glow shadows, glass or blur used as decoration.
- A coloured bar down one side of a rounded box; use a full border, a wash or an
  icon.
- Emoji or Unicode symbols standing in for icons.
- Monospace used to look technical rather than for code, paths or measurements.
- One border radius and one soft shadow on everything, whatever its rank.
- "→" appended to button and link text; metadata strung together with middle
  dots.

## Look-and-finish review

Run once the screen works, before writing the Playwright test. Look at the
rendered page in the browser, not at the code. Take screenshots at **1280px**
and **390px** wide (check where the layout breaks first).

Fix what is broken before what is ugly, in this order:

1. **Real content.** Long names, an item with many tags, zero, one and many
   items, very tall and very wide images. Nothing overflows, gets clipped or
   wraps into a mess.
2. **Hierarchy.** In three seconds: what is this page for, and what is its main
   action?
3. **Consistency.** The same element looks, sits and is named the same as on
   the other pages. No one-off spacing or colour.
4. **Interactive states.** Tab through the page: focus is visible everywhere,
   in an order that makes sense. Check hover, active, disabled and loading on
   each control.
5. **Contrast axe can miss.** Text on tinted washes, disabled text, placeholder
   text, text over images.
6. **Narrow screen.** At 390px: no sideways scroll, touch targets at least 44px,
   nothing that needs hover.
7. **Empty and first use.** The empty state reads as an
   invitation (what goes here, how to start), not as an error or a blank.
8. **Take one thing away.** Remove the decoration that serves nothing, and any
   debug code or dead style left behind.

Report the fixes made, with the screenshots, and name what is left for the
product owner to judge.

## Writing on the screen

Words are part of the design: use the user's own words, never invented ones;
here, how they read.

- Name things by what the user does, not by how the system is built.
- Active voice. A button says what happens ("Save changes", not "Submit"), and
  the result uses the same verb ("Publish" gives "Published").
- An error says what went wrong and how to fix it. No apology, nothing vague.
- Sentence case, plain verbs, no filler.

## Showcase screens

For a landing page, a portfolio or a client mockup, the aim flips: a distinct
point of view, not familiarity.

- **Start from the subject.** Its trade, materials and vocabulary are where
  distinct choices come from. Use real content throughout.
- **Plan before code:** a palette of 4 to 6 named hex values, the typefaces and
  their roles, a layout sketched in a sentence and an ASCII wireframe, and the
  one principle that makes this page its own.
- **Check the plan against the generic defaults** before building: a warm cream
  page with a serif display and a terracotta accent; a near-black page with one
  acid-green accent; a newspaper layout of hairline rules; the identical rounded
  card kit; an eyebrow label over every heading. If the plan would come out the
  same for any similar brief, change that part and say why. The brief's own
  words always win, including when they ask for one of these looks.
- **Spend boldness in one place.** One memorable element; everything around it
  quiet. The quality floor still holds: responsive, visible focus, reduced
  motion respected, readable contrast.
- Then run the look-and-finish review above.
