# figma-component-builder

A Claude Code skill that builds one design-system component in Figma from its
description file — every variant, state, theme and platform — bound to design
tokens rather than hardcoded values, with Mobbin as the style reference. It stops
for your review before anything is considered done, and only then writes the
description file back in sync.

Built for the case where the design system is the source of truth and the code is
a transcription of it, so a component that drifts from its spec is a defect.

**Version 1.0.0** · [Changelog](CHANGELOG.md) ·
[Releases](https://github.com/pavel-module/module-claude-skills/releases?q=figma-component-builder)

## Install

Clone the repository and symlink this skill into your Claude Code skills folder:

```bash
git clone https://github.com/pavel-module/module-claude-skills.git
ln -s "$PWD/module-claude-skills/figma-component-builder" ~/.claude/skills/figma-component-builder
```

`~/.claude/skills/` makes it available in every project; `<project>/.claude/skills/`
scopes it to one. Claude Code picks the skill up on the next session.

A symlink keeps one copy on the machine, so `git pull` updates every project at
once. To stay on a specific version, check out its tag in the clone:

```bash
git checkout figma-component-builder-v1.0.0
```

## Requirements

| What | Why | Notes |
|---|---|---|
| Figma MCP server | reads variables, writes components | the official server; the skill loads the `figma-use` and `figma-generate-library` skills before every write |
| Mobbin MCP | style references before designing | needs a Mobbin account; the skill keeps searches small on purpose |
| A design-system Figma file | the target — primitives and semantic tokens live there | the skill refuses to guess a file key, see below |
| Four project files | rules, token taxonomy, component specs, design⟷code map | named in the table below |

No scripts, no build step, nothing to install locally.

## Configure for your project

The skill reads four paths through symbols, so it works on any repository. Fill
the right-hand column once, in the table at the top of `SKILL.md`:

| Symbol | What the skill needs it for | Example |
|---|---|---|
| `<DS_CONTEXT>` | token architecture, hard rules, a11y floor, **and the Figma file keys** | `design-system/CLAUDE.md` |
| `<TOKEN_STRUCTURE>` | the authored token taxonomy and values | `design-system/tokens/structure.md` |
| `<COMPONENT_SPECS>` | one `.md` per component: states, props, tokens used | `design-system/components/` |
| `<PARITY_MAP>` | the design⟷code map, updated after a component is built | `design-system/component-parity.md` |

**Figma file keys are deliberately not in the skill.** You record them in
`<DS_CONTEXT>` and the skill reads them at run time. If that file does not name a
design-system file, the skill stops and asks rather than guessing — writing
components into the wrong Figma file is not an error you want to discover later.

## Use

Point the skill at one component spec:

```
Build the Button component from design-system/components/Button.md
```

It then works through six phases: reads the spec and the token taxonomy without
writing anything, pulls Mobbin references for the style, plans which semantic
tokens the component needs, builds it in Figma on its own page, stops for your
review, and — only after you approve — updates the spec file and the parity map
to match what was actually built.

One component per run, one page per component. Ask for a component whose spec
doesn't exist yet and it will ask you which one you mean rather than inventing a
component.

## How the token tiers work

Three tiers: `primitives` → `semantic/{colors,dimensions,typography}` →
`component/<name>`. The component binds **only** to its own
`component/<name>` collection, whose variables alias the semantic layer.

That indirection is the whole point. The component collection is single-mode, yet
Light/Dark and Desktop/Mobile still resolve correctly, because the *aliased*
semantic collections carry those modes. So a component gets a complete,
inspectable list of its own design decisions — `--button-bg`, `--button-radius` —
without duplicating the theme machinery, and renaming a semantic token never
silently repaints a component.

The rule that follows from it: if a needed value has no token, the skill adds the
token first and then binds to it. Hardcoding a hex because the token is missing is
treated as a gap in the token pipeline, not as a shortcut.

## Why the review checkpoint is mandatory

Phase 4 stops and waits, and the skill says to expect several rounds. This is not
politeness. A component that looks right in one theme at one size is the normal
output of a first pass; what catches the rest is a human looking at the variant
grid in both themes. Nothing is written to the spec file until that review passes,
so the description never claims a state that was never built.

The same applies to new tokens and new components: the skill creates neither
without asking first.

## Why the skill rewrites itself

The last phase is "improve this skill". After each finished component, whatever
was learned — a Figma API trap, a recipe that worked, a corrected assumption — is
folded back into `SKILL.md` as a dated entry.

Most of this file is that accumulation rather than anything designed up front. For
example: library assets do not survive a `use_figma` call, so every variable and
component has to be re-imported by key in each call — otherwise binding a paint
silently falls back to the raw colour you passed, and you get a black card instead
of an error. That cost an afternoon once and is now one line in the gotchas.

The practical effect is that the procedure gets better monotonically, and the next
run — yours or someone else's — starts where the last one finished rather than
where it began.

## Files

| File | What it does |
|---|---|
| `SKILL.md` | the procedure, the hard rules, and the accumulated recipes and gotchas |
