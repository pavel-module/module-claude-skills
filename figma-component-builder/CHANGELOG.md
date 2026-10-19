# Changelog

All notable changes to the **figma-component-builder** skill.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html),
read for a skill as:

- **MAJOR** — the procedure or the configuration layout changes in a way that
  breaks existing component specs, token tiers or parity maps;
- **MINOR** — a new capability, a new phase, a new rule in `SKILL.md`;
- **PATCH** — fixes and wording that change no behaviour.

## [Unreleased]

## [1.0.0] — 2026-10-19

First public release. Obtained by running the skill through 22 components of a
real design system, so the recipes and gotchas below come from builds rather than
from the Figma docs.

### Added

- Six-phase procedure: discover without writing → Mobbin references → plan the
  component tokens → build in Figma → mandatory review checkpoint → sync the spec
  and the parity map.
- Three-tier token architecture with components bound to a per-component
  `component/<name>` collection that aliases the semantic layer, so a single-mode
  component collection still resolves Light/Dark and Desktop/Mobile correctly.
- Six hard rules, including: a token for every visual property and no hardcoded
  values; add the missing token before binding; full coverage of every state in
  both themes and both platforms; a WCAG AA floor with visible keyboard focus and
  a ≥44px hit target; one component per page; English UI copy.
- Project configuration through four symbols (`<DS_CONTEXT>`, `<TOKEN_STRUCTURE>`,
  `<COMPONENT_SPECS>`, `<PARITY_MAP>`) so the skill carries no repository paths.
- Figma file keys read from the project's design-system context at run time, with
  an explicit stop-and-ask when none is named — the skill never guesses a file key.
- A standing final phase that folds new learnings back into `SKILL.md`, and the
  accumulated "Recipes & gotchas" section it has produced: library assets not
  surviving a `use_figma` call, variable-mode pinning on the root or the set
  rather than a component master, `INSTANCE_SWAP` keyed by id rather than key,
  typography being fully bindable, and the per-component traps found while
  building icons, buttons, inputs, list items, dividers and cross-file composites.
