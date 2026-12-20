# clean-architecture

Design a change at architecture level and write it as a plan a developer can build from: where each piece belongs, what each interface promises, how it holds under load and failure, and how the result will be judged. It stops at the design; it does not write the code.

## When it applies

Claude loads the `clean-architecture` skill when you ask it to design a feature, shape a module's or service's interface or data, decide where code belongs across repositories, or check whether a change fits an architecture.

A bug fix or a small change gets a light check, not a design study.

## What it does

1. **Grounds** the requirement in the code: modules touched, callers, existing pattern.
2. **Looks for what already does it** before designing anything new, then decides to extend, share or create.
3. **Shapes the modules**: one owner per piece of knowledge, dependencies pointing inward, deep interfaces.
4. **Checks the qualities** the change touches: load, efficiency, failure, data and contracts, security.
5. **Writes the plan**: approach, changes, contracts, delivery order, risks, acceptance.

## Installation

```
/plugin install clean-architecture@ne-claude-plugins
```

## Usage

```
Design how we add CSV export to the reporting service
Where should the retry logic live: in this service or the shared library?
Does this change fit our architecture?
```

A headless agent loads it with `claude --plugin-dir plugins/clean-architecture`; it also needs the `Skill` and `Read` tools.

## Plugin Structure

```
clean-architecture/
├── .claude-plugin/
│   └── plugin.json
├── skills/
│   └── clean-architecture/
│       ├── SKILL.md          # depth, vocabulary, the five steps
│       ├── DEPENDENCIES.md   # read when a change crosses a database, network or third party
│       ├── QUALITIES.md      # read when data, processes, load or contracts are involved
│       └── LICENSE           # MIT notice for the adapted material
└── README.md
```

## Credits

The vocabulary and depth principles are adapted from [`codebase-design`](https://github.com/mattpocock/skills) by Matt Pocock, under the MIT license.
