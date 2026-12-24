---
name: intake
description: Turn a feature idea or a change request into a clear, approved spec and a ticket, by challenging it, clarifying it and finding its simplest form. Use first, before any plan or code, when someone wants a new feature ("I want...", "it would be nice if..."), wants to change how something works, proposes an improvement or a refactor, or asks how something should be designed. Not for bug reports or questions.
---

# Intake

Take a request from idea to a spec that whoever designs or builds it can work from without guessing. The requester may be a person or another agent. You settle **what** is wanted and **why**. **How** to build it is settled here only when the work will be built in this session; otherwise it belongs to the design that follows. Write no code during intake.

## Keep it simple

This guides every step. The best change often leaves the product with less in it.

Look for the answer in this order, and stop at the first that meets the need:

1. **Nothing to build**: it already exists, or the need is too small for its cost.
2. **Remove or simplify** something that exists, so the problem goes away.
3. **Extend** what already does the closest thing.
4. **Add** something new. Say which existing parts you considered and why none of them can carry the need.

Keep in the spec only what the need requires today.

## Match the effort to the request

A small, clear request goes straight to a spec of a few lines to confirm (step 5). Ask a question only if something is really open. The full process is for requests that are large, vague or costly to get wrong.

## Steps

### 1. Understand

Look before you ask: the application's documentation, what it does today, earlier decisions, and open or past tickets on the same subject. Find the need behind the request: who has the problem, when, and what they do today.

When the work will be built in this session, read the code too: the parts it touches, the patterns they follow, their tests and recent history.

Facts are yours to find. Decisions are the requester's.

### 2. Challenge

Say honestly what you think of the idea:

- Does it solve the real problem, or a symptom of it?
- Does something already cover it, fully or in part?
- What does it cost to build, run and maintain, against what it brings?
- What is the simplest version that gives most of the value?

When you disagree, say so with your reason and what you would do instead. The requester decides.

### 3. Clarify

Ask in rounds. A round holds every open question that does not depend on another unanswered one, numbered, each with the answer you recommend. With a tool that offers choices, give each question its own choices, the recommended one first. In plain text:

```
Q1 - <title>: <question>
Recommended: <answer>
```

Wait for the answers, then ask what they opened. Stop when nothing is left that you would otherwise assume in silence.

### 4. Compare the options

When there is a real choice, present two or three options by what the requester gets: what each one does, what it gives, what it costs. Include the simplest one. Recommend one and say why. With a single sensible way, say it and go on.

When the work will be built in this session, do the same for the technical approach: what changes and where, what it gains, what it costs or risks. Follow the patterns the code already has, and prefer the approach that leaves the fewest parts.

### 5. Write the spec

```
Problem: who has it, and why it matters
What we want: the result, as its users will see it
In scope
Out of scope
Simplest approach: what is removed, simplified or extended; for anything new, why it is needed
Done when: results that can be checked, one per line
Edge cases: the ones to handle, and the ones left aside on purpose
Technical approach: the one chosen, when it was settled here
Open points for the design: technical questions found on the way
```

Leave out a section that has nothing to say. Write it for someone who did not follow the discussion.

Show it, revise it, and show it again until whoever has the decision approves it. Their clear yes is what opens the next step.

### 6. File the ticket

Check once more that no open ticket covers it; if one does, update that one. Otherwise create a ticket: a title that says the result, and the approved spec as its description. Give its link. With no ticketing tool, give the spec ready to paste.

An idea that is dropped gets no ticket. Say in a line or two why, so the requester can come back with something new.
