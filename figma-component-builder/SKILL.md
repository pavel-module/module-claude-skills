---
name: figma-component-builder
description: >-
  Build a single design-system component in the project's design-system Figma file from its
  description file. The user points this skill at a component spec — a .md describing one component
  (e.g. Button.md). Paths and Figma file keys are read from a configuration table in the skill. The skill reads the spec, pulls Mobbin style
  references, creates a dedicated Figma page, creates a component-token tier (aliasing the
  semantic layer) and builds the component bound to those tokens (all props/variants/states,
  both Light/Dark themes, both Desktop/Mobile platforms — never hardcoded values), asks the user
  to review in Figma, and only after approval updates the spec .md to match. Use whenever the
  user wants to create/build/materialize a specific DS component in Figma from its description.
---

# Figma Component Builder

Version 1.0.0 — see `CHANGELOG.md` for what changed.

Builds one design-system component in Figma from its description file, bound to a component-token
tier that aliases the existing semantic variables, with Mobbin as the style reference — then keeps
the description file in sync. **After finishing, improve this skill with what you learned (Phase 6).**

## Configure for your project

| Symbol | What the skill needs it for | Default (adapt) |
|---|---|---|
| `<DS_CONTEXT>` | token architecture, hard rules, a11y floor, **and the Figma file keys** | `design-system/CLAUDE.md` |
| `<TOKEN_STRUCTURE>` | the authored token taxonomy and values | `design-system/tokens/structure.md` |
| `<COMPONENT_SPECS>` | one `.md` per component: states, props, tokens used | `design-system/components/` |
| `<PARITY_MAP>` | the design⟷code map, updated after a component is built | `design-system/component-parity.md` |

**Figma file keys are deliberately not hardcoded here.** Record them in `<DS_CONTEXT>` — you need a
**design-system file** (primitives, semantic tokens, base components) and, if you compose screens, a
**higher-order file**. The skill reads them from there at run time. If `<DS_CONTEXT>` does not name
the design-system file, **stop and ask** — never guess a file key.

## Inputs

- **Component spec** — a `.md` file in `<COMPONENT_SPECS>` (e.g. `Button.md`, `Icons.md`).
  The user names it in the prompt. If they don't, ask which component before starting.
- **Target Figma file** — the **design-system** file from `<DS_CONTEXT>`; base components live there.
  The higher-order file is for composites and assembled screens — **not** used here (that is
  `screen-composer`'s job).

## Prerequisites (load before any Figma write)

- **Always load `figma-use` AND `figma-generate-library`** before calling `use_figma`, and pass
  both in `skillNames`.
- **Mobbin MCP** (`mcp__mobbin__search_screens`/`search_flows`); `mcp__mobbin__authenticate` if a
  search returns an auth error. Use `mode:"fast"`, small `limit` to keep context lean.
- Read `<DS_CONTEXT>` (rules, two surfaces, a11y floor) and `<TOKEN_STRUCTURE>`.

## Token architecture (3 tiers — bind components to the COMPONENT tier)

`primitives` → `semantic/{colors,dimensions,typography}` → `component/<name>`. The component you
build binds **only** to a per-component collection `component/<name>` (single "Value" mode) whose
variables **alias** the semantic layer. Theme (Light/Dark) and platform (Desktop/Mobile) still
resolve correctly because the *aliased* semantic collections carry those modes — the component
collection itself is single-mode. See the `component/button` collection as the reference shape.

## Hard rules (do not break)

1. **Create a `component/<name>` token for every visual property and bind to it — never hardcode,
   and don't bind components straight to semantic.** Component tokens alias semantic
   (`{variant}/bg/{state}` → `interactive/{variant}/bg/{state}`, `{size}/radius` → `radius/lg`,
   `label/{size}/size` → `body/{size}/size`, …).
2. **If a needed value has no token, add the token first** (semantic primitive/alias, or a
   component token) — never inline a raw literal. Surface real gaps to the user; a new primitive
   may warrant updating `<TOKEN_STRUCTURE>`/an ADR (we added `gray/0`, `gray/1000`, `gray/0-70`,
   `gray/1000-70` this way).
3. **Full coverage:** every state in the spec, **both themes** and **both platforms**.
4. **Accessibility floor:** WCAG AA, visible keyboard focus, ≥44px hit target, never
   meaning-by-color-alone. Holds in both themes.
5. **One component, one page.** Validate with `get_metadata` + `get_screenshot` at each milestone.
6. **All UI copy is English.** Every default/sample text you author — labels, buttons, titles,
   placeholders, helpers, statuses — is English, never Russian (the product ships in English; Russian is
   content-docs only). Local domain terms may stay (e.g. `PIB`).

## Workflow

### Phase 0 — Understand & discover (no writes)
Parse the spec's **Props** into a Figma model: choice props (`Variant`/`Size`/`State`) → **variant
set**; on/off slots → **boolean** props; icon slots → **instance-swap** props; text fields →
**text** props. Inspect the file (read-only `use_figma`): collections, variable names, existing
components (and their `key`/`id`), conventions. Match what's there.

### Phase 1 — Mobbin references
Search for the pattern; pull **analyst** and **onboarding** surfaces separately; note which informs
what. Through-line: clean, precise, restrained. **Skip with justification when the visual is fixed**
(e.g. a raw Phosphor icon set — Mobbin adds nothing). For stacked title+subtitle, references show a
**tight unit** (small line-height), not loose lines.

### Phase 2 — Plan the component tokens (map spec → semantic), confirm if non-obvious
List every component token and what it aliases: colors `{variant}/{role}/{state}`
(bg, label, supporting, icon, border) → `interactive/*`; dimensions `{size}/{padding-x,
text-padding-x, gap, radius, height}` → `space`/`radius` (or raw where no semantic exists, e.g.
`height`); typography `label|description/{size}/{font,size,weight,line-height,letter-spacing}` →
`semantic/typography` (label = strong weight). Flag gaps. A large/expensive token layer (Button ≈
130 tokens) is worth a quick confirm before generating.

### Phase 3 — Build in Figma
1. **Create the `component/<name>` collection + tokens** (batched calls; color aliases first, then
   dimension/typography). Set `scopes` on each.
2. **Build variants via a parameterized builder**, batched **one variant group (~12) per
   `use_figma` call** — bind fills/strokes/padding/gap/radius/min-height/type to component tokens.
   For 36–48 variants that's fine; don't avoid the matrix for a core component, just batch.
3. **`combineAsVariants`** → set; then **manually grid-layout** (set each child `x`/`y`,
   `resizeWithoutConstraints`). Add component properties (boolean/text/instance-swap) to the SET
   after combining, then wire each variant's layers via `componentPropertyReferences`.
4. **Validate both themes:** `set.setExplicitVariableModeForCollection(semanticColors, darkModeId)`
   → screenshot → revert. Confirm dark resolves through the component→semantic alias chain.

### Phase 4 — Review checkpoint (mandatory, expect several rounds)
Give the page/node link, post Light + Dark screenshots, list the decisions you made. **Stop and
wait for explicit approval.** This applies to **every** change, not just first builds — restyling or
reweighting an existing component (e.g. bolder icons) still ends with a review checkpoint before you
sync the spec or move on. Don't declare done and sync in the same turn. Reviews are iterative (Button took many): apply each change, then a
focused screenshot. **Prefer token edits over rebuilds** — color/type/dimension token changes
propagate to all variants instantly.

### Phase 5 — Sync the spec (only after approval)
Update the component's `.md` keeping the author's structure: anatomy/layout, size→token table,
color per variant, states, **tokens used per element**, responsive + theme behavior, a11y, one
do / one don't, Mobbin refs. Crisp, not bloated.

### Phase 6 — Improve this skill
After every finished component, fold new learnings (gotchas, recipes, patterns, corrected
assumptions) into **this file** so the next build starts smarter. This is a standing step.

## Recipes & gotchas (learned — Icons, Button, cross-file composites)

**Cross-file composites, library imports & theme modes (2026-07-17, building List Item → Sidebar →
Partner Card → Spinner → Status Chip and the S1 screens):**
- **Library assets do NOT persist across `use_figma` calls.** Re-import every DS variable/component by key
  in *each* call — `importVariableByKeyAsync` / `importComponentByKeyAsync` / `importComponentSetByKeyAsync`.
  `getVariableByIdAsync`/`getNodeByIdAsync` on a *library* id returns null/stale, and then
  `setBoundVariableForPaint` **silently falls back to the raw color you passed** (that's the “black card”
  bug — the fill wasn't bound at all). A higher-order composite can only import a new DS dep **after the DS Team
  Library is re-published**.
- **Mode pinning — pin the ROOT or the SET, never a component MASTER.** `setExplicitVariableModeForCollection`
  on a **component master bakes the mode into every instance** (breaks the other theme). Pin the **screen
  root** to preview a theme, and pin the **PAGE** to fix a master's canvas / library-thumbnail render
  without touching instances. Masters sometimes render in the wrong mode with *no* explicit mode set (a
  per-node quirk) → pinning the page fixes it. Rebuild the dark preview by cloning the pinned-light screen
  and pinning the clone Dark.
- **`createComponentFromNode(frame)`** promotes a laid-out frame to a component **and invalidates the old
  node ref** — capture x/y first. Use it for icons-from-SVG and for turning an assembled tile/sidebar into a
  component.
- **Exposed-instance text can desync** — a nested exposed instance may render the *component default*
  instead of its set value (e.g. account showed “List item”, not the name). **Re-set the property** to force
  re-sync.
- **INSTANCE_SWAP default = node `id`, not key** for local components (set on the SET; `preferredValues` use
  `{type, key}`). Surface nested props via `instance.isExposedInstance = true` per instance.
- **OPACITY variables are 0–100**, not 0–1. **`combineAsVariants` remaps live instances** to the matching
  variant — the clean way to add a `State` axis to an already-used component. **`clipsContent` on a component
  SET** frame truncates hugging variants → set the set frame non-clipping.
- **Storyboard a scenario** with a Figma **Section**; lay screens **horizontally in flow order**, each with
  its **light frame over its dark frame**.

**Icon component from a Phosphor SVG** (per `Icons.md`): fetch raw SVG
(`raw.githubusercontent.com/phosphor-icons/core/main/raw/regular/<name>.svg`), then:
`createNodeFromSvg` → set `frame.fills=[]` and **remove background children** (no stroke AND no
visible fill — the `<rect fill="none">` is *not* a `RECTANGLE` node, so match by paint, not type) →
`outlineStroke()` each stroked child into fills → `figma.flatten(children, frame)` to one vector →
bind its fill to a neutral default (`surface/primary/fg/icon`) → `frame.rescale(size/256)` →
`createComponentFromNode`; finally `comp.fills=[]`. Canvas sizes (16/24) are **fixed pixel-grid
geometry, not token-bound** (the icon exception). The single-`Vector` structure means the per-button
fill override **transfers across instance-swaps**. Keep filled glyph parts (e.g. the info/question dot
— a `<circle>` with no stroke) and only `outlineStroke` the *stroked* parts, then flatten everything.
- **Gotcha:** in `use_figma`, `node.outlineStroke()` returns the outlined vector but does **not**
  auto-parent it into the frame — you must `frame.appendChild(outlined)` *before* `node.remove()`,
  else `flatten([...frame.children])` throws "must be an array of at least one node".

**Change an icon set's weight (or restyle existing icons):** don't rebuild the components — **swap the
inner vector in place** so component IDs survive and every consumer's instance-swap stays wired. Per
component: `findOne(VECTOR)` = old; build the new glyph from the heavier Phosphor folder
(`.../raw/<weight>/<name>-<weight>.svg`, e.g. `bold` = `stroke-width:24`), capture the new vector's
frame-relative `x`/`y` *after* `rescale`, `comp.appendChild(newVec)`, reset its `x`/`y` (appendChild
rewrites them to preserve canvas position), rebind the fill, then `old.remove()`. Bold weight matches
Semi Bold labels; regular reads too light next to them.
- **Critical side effect:** replacing the vector gives it a **new node id**, which **orphans every
  consumer's per-instance fill override** keyed to the old vector (e.g. Button's variants bind each
  icon slot's nested vector to `{variant}/icon/{state}`). After swapping, the icons silently fall back
  to the icon component's own default fill (`surface/primary/fg/icon` = gray). You MUST **re-apply those
  overrides** on every consuming variant: walk each variant → `findAll(INSTANCE)` icon slots →
  `findOne(VECTOR)` → `setBoundVariableForPaint(fill,'color', <component token>)`. Verify by toggling
  the icon slots on in a preview (they're off by default, so the variant grid won't reveal the bug).

**Typography IS fully bindable** via `setBoundVariable` — `fontFamily`, `fontSize`, `fontWeight`,
`lineHeight`, `letterSpacing`, `fontStyle` all work (the figma-use ref's "not bindable" note is
outdated). Bind the full set to component typography tokens. Load the needed Inter styles first.

**INSTANCE_SWAP:** `addComponentProperty(name,'INSTANCE_SWAP', component.**id**)` — **id, not key**
(key throws "incompatible"). `preferredValues` use `key`. Binding a layer's `mainComponent` to the
property **forces every variant to the property's single default** — per-variant nested defaults are
NOT kept. So for per-size icons (sm 16 / md·lg 24): set the default to the 24 component and
**resize the sm slot instance to 16**. `editComponentProperty` changes default/preferredValues.

**Focus/error border:** a **bound stroke** is usually cleaner than a drop-shadow ring —
`field.strokes=[setBoundVariableForPaint(...,'color',T['border/focus'])]`, bind `strokeWeight` to a
`border-width` token, `strokeAlign='INSIDE'` (constant size, no reflow); apply only on the focus/error
variants. (A bound drop-shadow `{spread~2.5,radius:0,offset:0}` ring is the alternative if you want it
outside the shape.) A light-gray focus stroke reads subtle — reinforce focus with a cursor/bg shift.

**Adjusting a built component's contrast/colour (learned — Button/Input review):**
- *Recolouring a token ≠ applying it.* A "fix the border colour" task did nothing because the Secondary
  button had **`strokes: []`** — the `…/border/*` tokens existed but no stroke paint was ever attached.
  Before retuning a token, **inspect the node's actual `strokes`/`fills`** (and `strokeWeight`); if the
  paint is missing you must add it (`strokes=[setBoundVariableForPaint(...)]`, bind `strokeWeight`), not
  just edit the variable. Re-screenshot to confirm — token resolution alone can look "done" while the
  canvas is unchanged.
- *Verify contrast against the REAL surface, with numbers.* Canvas page-grey ≠ the product surface. Build
  a throwaway preview frame **bound to `surface/primary/bg`** and `setExplicitVariableModeForCollection`
  for each theme, drop the instance in, screenshot, then delete (`__`-prefixed name for easy cleanup).
  Resolve tokens to hex (walk alias chains) and compute WCAG ratios — don't eyeball. Non-text/UI edges &
  focus need **3:1**; text **4.5:1**.
- *A one-step gap may not exist in the ramp.* "A little lighter, but not all the way" needed a value
  **between** `gray/100` and `gray/200` — add a mid-step primitive (`gray/150`) + a theme-aware semantic
  (`surface/field/bg`) rather than forcing an existing step. Components bind the **semantic** (carries
  Light/Dark); never point a component straight at a single-mode primitive — it breaks the other theme.
- *Decouple before diverging.* Two components sharing one semantic (input field & secondary button both
  on `interactive/secondary/bg/default`) can't move independently until you give one its own token.
- *Swapping two semantic roles* (Primary ⇄ Contrast): snapshot all four mode-values **first**, then
  cross-assign (read-after-write contaminates). Swap bg+border+fg **together** so text stays legible.
  Role-named tokens survive a colour swap — but flag **accent side-effects**: anything keyed to the old
  accent role (here `interactive/primary` → the caret/focus ring) silently changes with it.

**Field & messages patterns (learned — Input):**
- *Inverse / per-state content → make it a VARIANT axis, not a boolean.* "Show placeholder when empty,
  value when filled" can't be one boolean's negation. A `Filled` variant axis lets each variant hardcode
  its own visibility AND bind different typography (e.g. resting label at value size vs floated label at
  a smaller size) — variants are separate components, so per-variant bindings are free.
- *Hidden-frame collapse rule (critical for asymmetric gaps).* An auto-layout frame whose children are
  **all** hidden does **NOT** collapse — it retains ~content height (verified with a hug-frame + screenshot,
  not just `.height`). Only a frame that is **itself hidden** at root is excluded (a visible sibling — the
  field — anchors the parent's hug). Consequence: you **cannot** get a different field→message gap (6) vs
  message→message gap (2) from a flat stack OR a sub-group with individually-hidden messages (phantom).
  Deliver it with a **single `Messages` frame gated by one `Show messages` toggle** (off → whole frame
  excluded → zero trailing), internal gap = the tight value, root gap = the loose value. The unavoidable
  reserve for any flat asymmetric gap equals the gap *difference*.
- *AND-gate a node's visibility by nesting.* To render iff (A AND B): outer frame `.visible=A`, inner
  `.visible=B`. Used so the description shows in the Error state only if it was already shown
  (`DescWrap.visible=Show messages`, `Description.visible=Show description`). Make the **outer** the
  default-OFF boolean — outer-visible + inner-hidden leaves a one-line phantom.
- *State-driven defaults (defaults are global per property).* To force something visible only in one
  state variant, **hardcode** `.visible=true` on that variant's node and drop its visibility prop ref
  (keep the `characters` ref) — e.g. the error message + its frame are hardcoded-on in `State=error`.
- *`resize()` fixes the sizing mode.* `comp.resize(w,h)` on an auto-layout sets `primaryAxisSizingMode`
  to FIXED — re-set it to `'AUTO'` afterward to restore hug. For preview instances, set
  `layoutSizingVertical='HUG'` after `resize` or toggled content overflows a fixed box.
- *Default variant* = first child **and** top-left in the grid — reorder children and position to control
  which combination new instances drop in as (we made `Filled=False, default` the default).

**Layout patterns:**
- *Icon-aware padding:* the frame uses the smaller **icon** padding; the **text column carries the
  remainder** as its own padding — text keeps spacing while icons sit at the tighter edge.
- *Constant height on an optional-content toggle (e.g. description):* bind a **`min-height`** per
  size + vertically center; hug won't keep height constant. (Trade-off: value-only sits at that
  height too.)
- *Stacked title+subtitle:* use **tight, component-specific line-heights** (not the loose body
  ones) so the pair reads as a unit; balance min-height so edge-gap ≈ inter-line gap.
- *Supporting/secondary text on a filled (colored/dark) bg:* use **white-alpha** (or black-alpha on
  an inverted/contrast variant), never gray — gray reads muddy on color. Add the alpha primitive if
  missing. `cornerSmoothing` (0–1) gives squircle corners.

**Token-gap watch — status text:** `surface/{status}/fg/text` is foreground *on* `surface/{status}/bg`,
so on a **neutral** surface it inverts wrong (near-white error text in Dark). For inline status/validation
text on a neutral bg, add/`alias` a `feedback/{status}/text` token (Light→`{hue}/700`, Dark→`{hue}/500`)
and **verify AA against the actual `surface/primary/bg` in both modes** before picking the aliases.

**Pure-scale component → bind to semantic, skip the component tier (learned — Space):** when a
component is just the semantic scale surfaced visually (a `Space` spacer = `space/*`; same shape a
`Divider` thickness or a radius demo would take), a `component/<name>` tier would alias 1:1 with zero
abstraction — skip it and bind the property **directly to semantic** (the atomic exception, alongside
`Icons`/`Cursor`). For Space: one `Size` variant per `space/*` step, each variant's **`height` bound via
`setBoundVariable('height', spaceVar)`**. Desktop/Mobile responsiveness is then **automatic** (the
`space/*` collection carries those modes) — no per-platform variant, and no Light/Dark concern for a
transparent frame. Gotchas: (a) a **0-value** dimension (`space/zero`) binds fine but Figma **clamps the
rendered frame to 1px min** — it's a true no-op, just note it; (b) `setBoundVariable('height', …)` works
on a plain/component frame (not the auto-layout HUG axis); (c) **`combineAsVariants` makes a NONE-layout
set** — position variants by explicit `x`/`y`, and **don't** set `itemReverseZIndex`/`layoutPositioning='ABSOLUTE'`
(both throw on a NONE-layout parent — they need `layoutMode !== NONE`); (d) **`defaultVariant` follows the
top-left position, not child index** — reordering children won't change it; to change the default, move
that variant to the lowest `y` (`x`). For a transparent spacer the variant **set renders blank** in a
flat screenshot — build a small **legend** (colored bars whose height binds to the same tokens, one column
per mode via `setExplicitVariableModeForCollection`) to prove the bindings + Desktop/Mobile diff, and keep
it on the page as a living spec.

**Hairline separator with exposed-Space margins (learned — Divider):** near-atomic (no `component/divider`
tier). The line = a **filled thin frame** (crisper than a 1px stroke): fill bound to a neutral border colour,
thickness bound to `border-width/sm` via `setBoundVariable('height'|'width', …)` — Horizontal binds `height`,
Vertical binds `width`; the long axis is Fill in use. Switchable margins = compose **exposed `Space`**: the
Horizontal variant is a VERTICAL auto-layout `[Space Top] · Line · [Space Bottom]` with
`mt.isExposedInstance=true`, so each Space's `Size` sets a top/bottom margin from the panel (default
`Size=zero`). Vertical stays a plain line — `Space` is a *height* spacer, so it can't give left/right margins;
the parent layout owns horizontal spacing. **Use exposed nested *variants*, not INSTANCE_SWAP, to pick a scale
step** — swap replaces the whole component (wrong tool for "just change the size"). *(There is **no
`node.exposedInstances` getter** — set `isExposedInstance` per instance; read it back to confirm.)* **Token
gap:** `surface/primary/border` is too faint for a divider on Dark (gray/800 on near-black
`surface/primary/bg`) — add a `-strong` sibling (`surface/primary/border-strong` = gray/300 L / gray/700 D)
rather than reusing `surface/info/border` (neutral but mis-named) or an `interactive/*` border.

**Composite component — composing existing instances (learned — Button Stack):** when a component is a
group of already-built components + some text (an action block, a list row, a card), instantiate the
child set and bind only the wrapper's own props.
- *Instantiate + configure:* `const inst = childSet.defaultVariant.createInstance();
  inst.setProperties({ 'Variant':'primary', 'Size':'lg', 'State':'default', 'Value#<id>':'Continue' })` —
  **variant** props use the bare name (`Variant`), text/boolean/swap use the full `name#id` key.
- *Inline per-child editing → expose the nested instance:* `inst.isExposedInstance = true` (settable on an
  instance inside a component/set) surfaces ALL that child's props on the parent's panel. Do it on every
  instance in every variant for consistency. (Without it, nested props only show when you select the child.)
- *Layout differences MUST be variant axes, never boolean props.* A Figma BOOLEAN component property can
  only drive **`visible`** — it CANNOT change `layoutMode`, `counterAxisSizingMode`, `layoutSizingHorizontal`
  (hug↔fill), or width (hug↔fixed). So "full-width toggle", "horizontal/vertical", "size" → **variant axes**,
  each variant baking its own layout. Nice UX bonus: a 2-option variant named **On/Off** (or True/False,
  Yes/No) auto-renders as a **toggle**; any other 2+ options render as a **selector/dropdown**. So a
  `Full width` On/Off axis + a `Direction` Horizontal/Vertical axis read exactly like a toggle + a picker
  (4 variants). A variant axis always shows in the panel even when another axis makes it a no-op (e.g.
  `Direction` while `Full width=Off`) — accept it or collapse to one combined axis.
- *Fill vs hug per variant:* full-width variant = root `counterAxisSizingMode='FIXED'` + `resize(W,…)`, then
  children `layoutSizingHorizontal='FILL'` (equal share in a horizontal row; full width in a vertical row).
  Hug variant = root `counterAxisSizingMode='AUTO'`, children `'HUG'`. **Hug width is driven by the WIDEST
  child** — a long description text will out-width hugged buttons and left-align them; note this (hug reads
  best with short/hidden text). Set children sizing **after** appending and **after** the root's width mode.
- *Composite placement:* a low-level reusable molecule (CTA block, list row) can live in the **DS file**
  beside the base components it consumes (simpler than cross-file linking) — reserve the separate composite
  file for page-level assemblies (nav/footer). This is an exception to the base/composite split; record it
  in an ADR (we did for Button Stack).

**Composite with a SIZE selector (learned — Title):** a header molecule = `[Space] → Title → (Subtitle)
→ [Space]`, composing the `Space` base component (exposed instances for inline size), `Size` variant axis.
- *Typography pure-scale → bind direct to semantic per variant.* When each `Size` variant's title is a 1:1
  surfacing of a `header/{size}` step, **don't** build per-size `component/<name>` typography tokens (zero
  abstraction) — bind `fontFamily/fontSize/fontWeight/lineHeight/letterSpacing` straight to `header/{size}/*`
  (same exception as Space). Keep the component tier for genuine **role** tokens only (title/subtitle
  **colours**, `title-gap`, `margin-x`). We deleted 10 redundant 1:1 type tokens this way.
- *Need an N-step selector but the scale has fewer steps? Extend the semantic scale first* (hard rule 2):
  to get a clean 4-step `sm·md·lg·xl` we added `header/sm`(24)/`header/lg`(32), **interpolating Desktop AND
  Mobile** from the neighbouring sizes (read existing `header/*` both modes first) so it stays responsive.
  Better than mismatched names (Title `sm` → `header/xs`).
- *Build the set by clone-and-rebind, not 4 from scratch.* Build one full variant (`Size=xl`), then for the
  others **clone it and rebind only the title's 5 type vars + `fontName` style** (600→`Semi Bold`,
  700→`Bold`) + the variant name. Far fewer ops than rebuilding the whole structure ×N.
- *Props go on the SET after `combineAsVariants`.* Build variants **without** boolean/text props, combine,
  then `set.addComponentProperty('Show subtitle','BOOLEAN',…)` / `'Title'`/`'Subtitle'` TEXT, and per
  variant wire `text.componentPropertyReferences = {characters: KEY, visible: SHOWKEY}` and
  `inst.isExposedInstance=true` on each nested `Space`. (Adding props pre-combine then cloning leaves
  dangling per-clone property ids.)
- *`margin-x` as root L/R padding* (→ `space/md`, 16) matches Input/Button Stack — bind `paddingLeft`/
  `paddingRight` to it; root item-spacing 0 (the `Space` instances own the vertical rhythm).

**Tabs / moving-indicator components (learned — Tabs):**
- *Reserve the indicator, don't absolute-position it.* For underline tabs (or any "active marker moves
  between items"), **don't** absolutely-position the active underline (fiddly inside auto-layout). Make the
  tab a **VERTICAL** stack `[content row] + [indicator]` where the indicator is present in **every** variant
  — bound to a `track` colour when inactive, the dark `indicator` colour on Active. Constant height → the
  selection can move with **no row jitter**, and no separate container-track element is needed.
- *Continuous baseline = compose the bar at `itemSpacing = 0`.* Adjacent tabs' reserved baselines join into
  one line; the active segment is simply darker (matches Clerk/Twenty/LangSmith). Keep a `container-gap`
  token for an optional *spaced* style, but the default bar uses 0. Padding (not gap) separates the tabs.
- *Indicator frame in a hug-width vertical parent:* `createFrame` → append → `resize(10,2)` (give it a size)
  → `layoutSizingHorizontal='FILL'` (stretches to the parent's hug width = the content row's width) →
  `setBoundVariable('height', thicknessVar)`. The content row (a horizontal auto-layout, `height` bound,
  center/center) carries the padding, so the FILL indicator underlines the whole padded tab.
- *`isExposedInstance` must be set AFTER `createComponentFromNode`.* Setting it on an instance inside a plain
  FRAME throws *"Instance must be contained within a component or component set to be exposed."* Build the
  bar frame with its instances, **promote to a component, THEN** `comp.findAll(INSTANCE)` → set
  `isExposedInstance=true` on each.
- *Strong label weight while keeping typography pure-scale:* bind `font/size/lineHeight/letterSpacing` to
  `body/{size}/*` but bind **only `fontWeight` to `body/{size}-strong/weight`** (Semi Bold 600). A
  regular-weight tab label "sinks"; strong reads confident. Applying it after the build is a cheap
  per-variant rebind of just the one field — load the resolved style first.
- *Per-variant icon size + one swap default:* variants are separate components, so Standard can hold a 24
  icon and Compact a 16 directly — but after binding the icon's `mainComponent` to the INSTANCE_SWAP prop
  (single default = the 24 component), Figma can snap the size, so **re-assert `icon.resize(16,16)` on the
  compact variants after wiring the swap** (same shape as Button's sm-16 slot).

**Editing an already-consumed component IN PLACE (learned — List Item right cluster + Indicator):** when a
component is already instanced across a product file, you must extend it **without recreating value-bearing
nodes** — instance overrides are keyed by **property KEY** (`Label#378:25`), not node path.
- *The preservation invariant:* (a) never delete/recreate the nodes that carry text/swap refs, (b) keep every
  existing property key, (c) **add only**, (d) default any new BOOLEAN **off** so existing instances render
  byte-identical. You CAN move a bound node into a new wrapper frame — its `componentPropertyReferences`
  travel with it, overrides survive. Proven: 12-variant List Item restructured live, consumer instances intact
  (verified by re-reading `Right Item.componentPropertyReferences` + a variant-grid screenshot — unchanged).
- *Library-import ids ≠ local ids (big time-sink).* `importComponentSetByKeyAsync(key)` returns a **detached
  library reference** (`parent === null`, its own id e.g. `497:70`) — readable, but `getNodeByIdAsync(thatId)`
  and mutations on it fail/return null. To MUTATE the **local** master: get all pages via a read-only
  `figma.root.children.map(p=>({id,name}))` (`get_metadata` with no nodeId only lists the first page),
  `setCurrentPageAsync(thePage)`, then `page.findOne(n=>n.type==='COMPONENT_SET' && n.name===…)` — the local
  set has a **different** id (`377:41`).
- *Don't silently fall back to raw values when a `boundVariables` read looks empty.* A first read reported the
  Label typography as unbound, so raw font values got copied onto the new Right Text (a hardcode the user
  caught). A cleaner read showed the Label **does** bind `fontFamily/fontSize/lineHeight/letterSpacing/
  fontWeight` → `body/sm/*`. When mirroring a sibling's type, **bind the new node to the same `body/{size}/*`
  semantic vars** (pure-scale, no component type tier), never copy resolved raw values — and re-verify the
  source's `boundVariables` before trusting "it's unbound."
- *Model "always-optional" as a TOGGLE, "mutually-exclusive" as a SWAP selector.* First pass gave three
  controls (text toggle + icon swap + indicator toggle) — redundant/lopsided. Cleaner: Right Text = a
  **toggle** (independent), Right Item = an **INSTANCE_SWAP selector** whose `preferredValues`
  `[iconA, iconB, <COMPONENT_SET>]` reads as an "iconA / iconB / dot" picker (a set in preferredValues inserts
  its default variant with its own axis still adjustable). `set.editComponentProperty(key,{preferredValues})`
  updates the menu without touching existing overrides.
- *For multi-part optional content (value + subtext) reuse the existing sub-component as an EXPOSED instance,
  don't hand-roll a native text node.* A native single-line text node (+ a List Item-level TEXT prop) can't
  carry a subline; instancing the built `Right Text` component (`Value` + `Subtext` + `Show subtext`) with
  `isExposedInstance=true` surfaces all its props on the row, gated by the List Item's `Show right text`.
  When you switch native-node → component-instance, delete the now-orphaned List Item TEXT prop (the value
  lives in the nested instance). Check for an existing sub-component before building a node from scratch.
- *Delete a property safely:* remove the nodes that reference it FIRST (they hold `…References.visible`), then
  `set.deleteComponentProperty(key)`. Removing a session-added, default-off prop is safe (instances only held
  the default). *Swap to a specific variant by id:* `inst.setProperties({'Right Item#378:40':'<variantNodeId>'})`
  (e.g. the red Indicator) — resolve cross-page variant nodes via `getNodeByIdAsync` first (loads their page).
- *Status dot → bind to the existing `risk/*/fill` ramp, don't invent parallel status tokens.* The ramp
  (`risk/{low,moderate,elevated,high,unknown}/{fill,text}` + `track`) already exists; **`fill`** = vivid
  (bright — usually what's wanted), **`text`** = darker AA-safe. For a dot **paired with a text label** the
  vivid `fill` is right even though green/orange dip below 3:1 on Light (acceptable — colour is supplementary,
  never the sole signal; document that a11y call). I created `feedback/*/solid`, the user pointed at `risk`,
  I rebound + deleted mine — check for an existing ramp before adding colour tokens.

**Tooling:** only the **last** `node.screenshot()` renders in a tool result — separate calls per
theme if you need both shown. To prove "no trailing/phantom", screenshot on a **contrasting backdrop**
(a colored hug-frame) — `.height` reads can be stale. `use_figma` is atomic (a failing script changes
nothing) — on error, read the message, fix, retry. Keep ≲12 logical ops per call.

## Notes & order

- Don't silently reverse a documented decision; if a build forces one, open/append an ADR and tell
  the user.
- **Build `Icons` before components that consume them** (Button needs the icon set for its swap
  slots) — even though `CLAUDE.md`'s nominal order lists Icons later.
- **Atomic, repeated bits → their own base component on their own page** (like `Icons`, `Cursor`,
  `Space`): bind the relevant property **directly to a semantic** token (the atomic exception — no
  component tier) — a fill for `Icons`/`Cursor`, a `height` for `Space`. Fixed/scale geometry.
  Consumers use **instances** (which survive page moves — they reference by id) and inherit the bound
  value. Pull these out when the user signals reuse ("will help in future").
- One component per run. Nominal order: Button → Input → List Item → Tabs → Icons → Space →
  Divider → Toggle (Icons + Cursor in practice first).
