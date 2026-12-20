---
name: architecture-design
description: Design a change at architecture level, clean, reusable and sized to its real load, as a plan a developer can build from. Use when designing a feature, shaping a module's or service's interface or data, deciding where code belongs across repositories, or reviewing whether a change fits an architecture.
---

# Architecture design

A good design is the **smallest** one that carries the requirement, sits where the next change will look for it, and holds at the load it will really get.

## Depth

You design; the developer builds. Decide what is costly to change later: where things live, what each module promises its callers, how data is stored, the order of delivery. Leave functions, code and tests to whoever builds it.

- **Search before you open.** Read structure, interfaces and callers. Open an implementation only when a design choice depends on what it does.
- **Run nothing to try an idea out.** Write an unproven assumption down as the first thing the developer checks, with what changes if it is false.
- **Match the effort to the change.** A bug fix or a small change gets steps 1 and 2 and a few lines. A step that changes nothing in the design takes one line or none.

## Words

- **Module**: anything with an interface and an implementation: a function, a package, a service.
- **Interface**: everything a caller must know: inputs, outputs, invariants, ordering, errors, configuration, performance.
- **Deep**: much behaviour behind a small interface. **Shallow**: the interface is nearly as complex as what it hides.
- **Seam**: where behaviour can change without editing the caller.
- **Adapter**: what fills a seam: the real dependency, or its stand-in in tests.

## Steps

### 1. Ground it in the code

Write down the requirement, its constraints, the modules it touches, who calls them, and the pattern the code already follows. Follow that pattern unless it is what makes the change hard; then say so and design its replacement.

Done when every claim the design rests on names the file it comes from.

### 2. Find what already does it

Before designing anything new, search in this order: the repository, the shared libraries, the organisation's other applications, the standard library and installed dependencies, then a maintained third-party one.

Then decide where each piece lives:

- **Extend** the module that owns the concept. This is the default.
- **Share** it when a second real user exists, or when it is by nature every application's (authentication, telemetry): it goes in the shared library, and the design names every repository that moves to it.
- **New** module only when no existing one owns the concept. With one user it stays in that application, behind an interface that would let it move.

Done when each new thing in the design says what you searched and why nothing there serves.

### 3. Shape the modules

- **One owner** for each piece of knowledge: a rule, a schema, a mapping lives in one place and the rest asks it.
- **Dependencies point inward**: domain logic knows nothing of the framework, the database or the transport. They are passed in.
- **Deep over shallow**: few entry points, simple parameters, much hidden. The deletion test: delete the module in your head; if the complexity vanishes it was a pass-through, if it reappears in every caller it earns its place.
- **A seam needs two adapters** (usually production and test). With one, write the plain code.
- **The interface is the test surface**: if testing it means reaching past it, the shape is wrong.

When the interface is new and others will depend on it, **design it twice**: sketch two or three radically different ones (fewest entry points; the common caller trivial; ports and adapters), compare them on depth and on where a change lands, then pick one.

For merging shallow modules, or a change that crosses a database, a network or a third party, read [DEPENDENCIES.md](DEPENDENCIES.md).

### 4. Test it against reality

If the change stores data, crosses a process, runs more often as usage grows, or changes a contract someone else reads, go through [QUALITIES.md](QUALITIES.md) and answer each part that applies.

Done when each applicable part has an answer in the design, with a number where it asks for one.

### 5. Write the plan

Put it in whatever document the task asks for, keeping only the parts that have content:

- **Approach**: a few lines, and why it beats the best alternative.
- **Changes**: per repository, which module and what it must now do.
- **Contracts**: each interface, event or schema added or changed: what goes in, what comes out, the errors. Field names and types, not code.
- **Order**: what is delivered first, and what keeps working between two steps.
- **Risks**: what could break, and the assumption each rests on.
- **Acceptance**: the behaviour to observe, in plain words, including the failure that matters most.

Done when a developer who has not read your research knows what to build and how it will be judged, and no design decision is left to them.

A choice that belongs to whoever asked for the change (cost, a new dependency or service, behaviour the requirement leaves open) goes to them with the options and your recommendation.

---

Vocabulary and depth principles adapted from Matt Pocock's `codebase-design` skill (MIT, see [LICENSE](LICENSE)).
