---
name: Unflincher
description: A private journal archive read as a precision optical instrument, not a dashboard.
colors:
  bg: "#0c0d0d"
  chrome: "#101212"
  entry-plane: "#131616"
  commentary-plane: "#181b1b"
  soft-surface: "#202524"
  text: "#efeee9"
  prose: "#c9cbc6"
  tertiary: "#9a9f9b"
  label: "#808682"
  muted: "#5f6662"
  rule: "#303533"
  rule-strong: "#484f4b"
  control-border: "#68716c"
  accent: "#b78a68"
  accent-text: "#ddb99f"
  accent-soft: "rgba(183, 138, 104, 0.14)"
  warn: "#c5a46d"
  warn-soft: "rgba(197, 164, 109, 0.14)"
  danger-text: "#dda49b"
  danger-border: "#875650"
  danger-soft: "rgba(187, 91, 78, 0.14)"
typography:
  display:
    fontFamily: "IBM Plex Sans Condensed, Arial Narrow, sans-serif"
    fontSize: "clamp(2.25rem, 4vw, 3.75rem)"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "IBM Plex Sans Condensed, Arial Narrow, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.02em"
  title:
    fontFamily: "IBM Plex Sans Condensed, Arial Narrow, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.01em"
  reading:
    fontFamily: "IBM Plex Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.0625rem"
    fontWeight: 400
    lineHeight: 1.8
    letterSpacing: "normal"
  body:
    fontFamily: "IBM Plex Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.66
    letterSpacing: "normal"
  control:
    fontFamily: "IBM Plex Sans Condensed, Arial Narrow, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1
    letterSpacing: "0.015em"
  readout:
    fontFamily: "IBM Plex Mono, SFMono-Regular, Consolas, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.2
    letterSpacing: "normal"
    fontFeature: "tabular-nums"
  label:
    fontFamily: "IBM Plex Mono, SFMono-Regular, Consolas, monospace"
    fontSize: "0.6875rem"
    fontWeight: 400
    lineHeight: 1
    letterSpacing: "0.08em"
    fontFeature: "tabular-nums"
rounded:
  sm: "0.125rem"
  md: "0.25rem"
  lg: "0.375rem"
  pill: "999px"
spacing:
  space-1: "0.25rem"
  space-2: "0.5rem"
  space-3: "0.75rem"
  space-4: "1rem"
  space-5: "1.5rem"
  space-6: "2rem"
  space-7: "2.75rem"
  space-8: "4rem"
components:
  button:
    backgroundColor: "{colors.commentary-plane}"
    textColor: "{colors.text}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    padding: "0.65rem 1rem"
    height: "2.75rem"
  button-hover:
    backgroundColor: "{colors.soft-surface}"
    textColor: "{colors.text}"
  button-accent:
    backgroundColor: "{colors.text}"
    textColor: "{colors.bg}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    padding: "0.65rem 1rem"
    height: "2.75rem"
  button-accent-hover:
    backgroundColor: "{colors.accent-text}"
    textColor: "{colors.bg}"
  button-danger:
    backgroundColor: "{colors.danger-soft}"
    textColor: "{colors.danger-text}"
    typography: "{typography.control}"
    rounded: "{rounded.md}"
    padding: "0.65rem 1rem"
    height: "2.75rem"
  button-disabled:
    backgroundColor: "transparent"
    textColor: "{colors.label}"
    rounded: "{rounded.md}"
  input:
    backgroundColor: "{colors.commentary-plane}"
    textColor: "{colors.text}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0.75rem"
    height: "2.75rem"
  input-focus:
    backgroundColor: "{colors.commentary-plane}"
    textColor: "{colors.text}"
    rounded: "{rounded.md}"
  nav-link:
    backgroundColor: "transparent"
    textColor: "{colors.tertiary}"
    typography: "{typography.control}"
    rounded: "0"
    padding: "0 clamp(0.75rem, 1.6vw, 1.5rem)"
    height: "4.75rem"
  nav-link-hover:
    backgroundColor: "{colors.soft-surface}"
    textColor: "{colors.text}"
  nav-link-active:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.text}"
  reading-plane:
    backgroundColor: "{colors.entry-plane}"
    textColor: "{colors.prose}"
    typography: "{typography.reading}"
    rounded: "{rounded.lg}"
    padding: "clamp(2rem, 4vw, 4rem)"
    width: "100%"
  rail-panel:
    backgroundColor: "{colors.commentary-plane}"
    textColor: "{colors.prose}"
    rounded: "{rounded.md}"
    padding: "1.5rem"
    width: "18rem"
  archive-row:
    backgroundColor: "transparent"
    textColor: "{colors.text}"
    typography: "{typography.body}"
    rounded: "0"
    padding: "0 1.5rem"
    height: "3.35rem"
  archive-row-hover:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.text}"
  notice:
    backgroundColor: "{colors.commentary-plane}"
    textColor: "{colors.prose}"
    rounded: "{rounded.sm}"
    padding: "1rem"
  status-readout:
    backgroundColor: "transparent"
    textColor: "{colors.tertiary}"
    typography: "{typography.label}"
    rounded: "0"
---

# Design System: Unflincher

## Overview

**Creative North Star: "The Optical Aperture Instrument"**

Unflincher is built to feel like a piece of blackened-aluminum measuring equipment that happens to hold a journal archive. Every surface is a machined plane: near-black (`#0c0d0d`), squared off at 2–6px, separated from its neighbours by a single hairline rule rather than by a drop shadow or a card gutter. Text is bone-white ink engraved onto that metal. There is exactly one warm colour in the entire system, an oxidized copper (`#b78a68`), and it is spent only where the instrument is actually pointing: focus, selection, active route, streaming output, evidence marks. Everything else is neutral.

The refinement comes from proportion and precision, not decoration. Planes are large and confident — an entry, a report, or a draft occupies a full-viewport reading field with a strictly capped 46–52rem measure inside it. Structural boundaries are calibrated: the top bar, the page heading, the entry plane, and the writing editor all carry a repeating 1px tick strip along their edge, the way a rule carries graduations. Numbers are treated as instrument readings — always IBM Plex Mono, always tabular, always small. Nothing in this system uses a number as a trophy.

Motion is a mechanism, not an atmosphere. Nothing loops for decoration. Animation exists in four places only: a panel resolving into focus (`focus-resolve`, a blur-and-clip-path settle), a selection mark travelling under a tab or nav cell, the timeline rail's baseline drawing itself once on load, and pulse states that report live work (streaming caret, generating status glyph, skeleton). Every one of them is neutralized under `prefers-reduced-motion: reduce`, and the whole system survives `forced-colors: active` with its decorative strips suppressed and its state marks handed back to the OS.

**Key Characteristics:**
- One accent hue, spent only on state — never on a resting surface
- Four-step neutral plane tonality carrying depth before any shadow does
- Hairline (1px) rules as the primary structural device
- Calibrated tick strips on structural edges; circles reserved for chronology and state
- Three self-hosted IBM Plex faces with strictly separated jobs
- Expansive planes containing a hard-capped reading measure
- Motion only where real state changes; full reduced-motion and forced-colors fallbacks

## Colors

A single warm copper accent set against a cold, near-black neutral ramp of blackened metal and bone-white ink.

### Primary
- **Oxidized Copper** (`#b78a68`): The instrument's only chromatic voice. Used exclusively as a *mark*: the 2px underline under the active nav cell and the segmented-tab thumb, the 1px left edge of an assistant message or a stream surface, the 1px indicator on a hovered archive row, the ring of an active year dial, the filled progress bar, the inset right edge of the accent button, and the `::selection` fill. It is never a page background and never a body-text colour.
- **Copper Light** (`#ddb99f`): The legible form of copper, for copper-coloured *text* and for focus outlines. Body copper text (`.perspective-indicator`, `.report-stat-value`, the active year count) always uses this lighter step, never `#b78a68`, so contrast holds on the entry plane.
- **Copper Wash** (`rgba(183, 138, 104, 0.14)`): A 14%-alpha copper film. The only accent *fill* permitted, used for the active nav cell, the selected segmented tab, the active session row, and archive row hover.

### Secondary
- **Brass Warning** (`#c5a46d`): In-progress and busy states only — the left edge of a `.generation-state`, the border of a generating status glyph, the busy notice tone. It reads as work happening, distinct from copper's "this is selected".
- **Oxide Red** (`#dda49b` text, `#875650` border, `rgba(187, 91, 78, 0.14)` fill): Destructive and failed states. Applied as a left-edge recolour and a bordered button, never as a full-bleed alert plane.

### Neutral
- **Instrument Black** (`#0c0d0d`): The page ground. Everything else sits on top of it.
- **Chrome** (`#101212`): The fixed top bar and the archive table header — the machined chassis, one step above the ground.
- **Entry Plane** (`#131616`): The primary reading and content plane: entry record, report document, writing editor, archive index, empty state, timeline year index.
- **Commentary Plane** (`#181b1b`): The secondary/apparatus plane: side rails, notices, composers, dialogs, inputs, buttons at rest.
- **Soft Surface** (`#202524`): Interactive raise on hover, plus inline code and skeleton fills.
- **Bone White** (`#efeee9`): Headings, active labels, and any text the eye is meant to land on first.
- **Prose Grey** (`#c9cbc6`): Running body copy in every reading plane.
- **Tertiary Grey** (`#9a9f9b`): Metadata, timestamps, mono readouts, inactive nav.
- **Label Grey** (`#808682`): Mono field labels, placeholders, disabled text.
- **Muted Grey** (`#5f6662`): Default underline colour for inline links; the quietest legible ink.
- **Hairline** (`#303533`) and **Hairline Strong** (`#484f4b`): The two rule weights. `rule` divides items inside a group; `rule-strong` divides one structural region from another.
- **Control Border** (`#68716c`): The resting stroke on anything the user can operate — buttons, inputs, selects. This is the one neutral that exists purely to say "this is a control".

### Named Rules

**The Single Copper Rule.** There is one accent hue in this system and it marks state, never material. Copper may appear as a 1px edge, a 2px underline, a small circular ring, a filled progress track, or a 14%-alpha wash — and nowhere else. If a surface is copper at rest, the rule is broken.

**The Two Coppers Rule.** `--accent` (`#b78a68`) draws marks; `--accent-text` (`#ddb99f`) writes text and draws focus outlines. Never invert them: copper-on-dark text at the mark weight does not hold contrast.

**The Left-Edge Tone Rule.** A panel's tone is set by recolouring its left border only. `border-left-color` carries the whole vocabulary — copper for saved and for assistant voice, brass for busy, oxide for failed, muted for neutral — while the panel's background, radius, and remaining three borders stay identical. Tone never changes a plane's fill.

## Typography

**Display Font:** IBM Plex Sans Condensed (self-hosted woff2, 400/600, with `Arial Narrow` fallback)
**Body Font:** IBM Plex Sans (self-hosted woff2, 400/600, with `ui-sans-serif, system-ui` fallback)
**Label/Mono Font:** IBM Plex Mono (self-hosted woff2, 400, with `SFMono-Regular, Consolas` fallback)

**Character:** One superfamily, three jobs, no drift. Condensed does structure — it is narrower and tighter than the archive it labels, so headings and controls read as engraved plate rather than as content. Regular does prose, generously leaded, because the archive is the product. Mono does anything measured. All three are self-hosted with `font-display: swap` and `font-synthesis: none`, so a missing weight never gets faked.

### Hierarchy
- **Display** (Condensed 600, `clamp(2.25rem, 4vw, 3.75rem)`, 1.02–1.04, `-0.035em`): Page titles and the writing-desk title field. Capped at `28ch` on the entry record so a long title still breaks as a shape, not a paragraph.
- **Headline** (Condensed 600, 1.5rem, `-0.02em`): Section heads inside documents and panels.
- **Title** (Condensed 600, 1.125rem, `-0.01em`): Panel and step heads.
- **Reading** (Sans 400, 1.0625rem, 1.8): Entry prose, reflection prose, report prose, conversation copy, and the writing body. Measure is capped at 46rem (`--measure`) to 52rem depending on plane; `text-wrap: pretty` is on.
- **Body** (Sans 400, 1rem, 1.66): Interface copy outside reading planes.
- **Control** (Condensed 600, 0.85–0.875rem, `0.015–0.02em`): Buttons, nav cells, segmented tabs, mobile tabs. Controls are always Condensed — that is what separates a control from a sentence.
- **Readout** (Mono 400, 0.75rem, tabular): Report stat values and other live figures.
- **Label** (Mono 400, 0.6875rem, `0.04–0.08em`, uppercase in structural positions): Field labels, column headers, stamps, year labels, status marks, version indexes.

### Named Rules

**The Three Face Rule.** Condensed for structure, Sans for prose, Mono for anything measured. A face never takes another's job: no Mono headings, no Condensed paragraphs, no Sans timestamps.

**The Tabular Truth Rule.** Every figure that can change — dates, counts, word totals, version numbers, densities, wellbeing scores — is IBM Plex Mono with `font-variant-numeric: tabular-nums`. Numbers must not shift horizontally when they update; a readout that jitters is a readout you cannot trust.

**The No Hero Metric Rule.** Numbers never take display scale. The largest figure anywhere in the shipped build is a 0.75rem mono report stat; year counts sit at 0.75rem inside a 3.4rem dial; word counts sit at 0.6875rem. Statistics are calibration marks, not headlines. Never promote a count to a heading size to make it feel impressive.

## Layout

**Chassis.** A fixed 4.75rem top bar (`--bar-height`) spans the viewport as `grid-template-columns: var(--brand-width) minmax(0, 1fr)` — a 12rem brand cell with a 1px right rule, then the navigation band. The page shell clears it with `padding: calc(var(--bar-height) + var(--space-7)) clamp(1rem, 4vw, 4rem) 4rem`. Content is full-bleed inside that padding; the app has no centred `max-width` column. The public site instead centres on a 105rem container (`--container`) with the same bar height.

**Two-part page model.** Every working page is a document plus an apparatus rail: report is `minmax(0, 1fr) 18rem`, writing desk is `12rem minmax(0, 1fr)`, conversation is a session ledger beside a workspace. Rails are `position: sticky; top: calc(var(--bar-height) + var(--space-6))` and sit on the commentary plane; documents sit on the entry plane. At 43.75rem every one of these collapses to a single `1fr` column with `--space-5` gap.

**Spacing rhythm.** An eight-step scale from 0.25rem to 4rem (0.25 / 0.5 / 0.75 / 1 / 1.5 / 2 / 2.75 / 4rem). Panel padding is `--space-5` (1.5rem) or `--space-7` (2.75rem); plane padding is `clamp(var(--space-6), 4vw, var(--space-8))`. Gaps between siblings step down: `--space-5` between regions, `--space-3` inside a row, `--space-2` between a label and its value.

**Density.** Tabular regions are tight and consistent: archive rows are 3.35rem tall on a `7rem minmax(0,1fr) 4rem 7rem` grid, reflowing to `5.25rem minmax(0,1fr) 2.5rem auto` on mobile where the title unclamps from one ellipsized line to full wrap. Table density is never traded for cards.

**Breakpoints.** Three, all in rem: 56rem (brand cell narrows to 9rem, brand mark drops), 48rem / 43.75rem (single-column collapse; the top bar changes from `fixed` to `sticky` and stacks brand over nav), 34rem (public header goes fully vertical).

### Named Rules

**The Horizontal Instrument Rule.** Primary navigation is a horizontal band of divided cells inside the top bar at every width. It scrolls horizontally (`overflow-x: auto`, scrollbar hidden) rather than collapsing into a hamburger, and it announces its own overflow with a 1.75rem sticky gradient fade terminated by a 1px copper right edge. Destinations stay visible; the instrument never hides its controls behind a menu.

**The Reading Plane Rule.** A reading plane is full-width; the text inside it is not. Planes fill their column, and the prose within is capped at `--reading-max` (48rem) / `--measure` (46rem) / 52rem depending on surface. Never widen the measure to fill the plane, and never shrink the plane to fit the measure.

**The Sticky Rail Rule.** Apparatus (report rail, session ledger, writing ledger) sticks below the bar on desktop and goes static in flow on mobile. Rails never become drawers or modals.

## Elevation & Depth

Depth is material, not lighting. The system stacks four neutral plane values — ground `#0c0d0d`, chassis `#101212`, content `#131616`, apparatus `#181b1b`, with `#202524` as the interactive raise — and separates them with 1px hairlines. That tonal ladder plus the rule does nearly all the work. On top of it, most planes carry a very low-alpha `linear-gradient(112deg, rgba(255,255,255,0.02), transparent 34%)` sheen, which reads as light grazing across brushed metal rather than as a gradient.

Shadows exist, but only as ambient seating: wide, soft, pure black, zero horizontal offset. They never define a shape and never appear on hover. Below 43.75rem, plane shadows are dropped entirely (`box-shadow: none` on `.entry-record`, `.report-document`, `.writing-editor`, `.workshop-main`) because a small viewport has no room for the implied space.

### Shadow Vocabulary
- **Plane seat** (`box-shadow: 0 1.2rem 3rem rgba(0, 0, 0, 0.18)`): Full reading planes — entry record, report document, writing editor. Removed under 43.75rem.
- **Panel seat** (`box-shadow: 0 0.65rem 1.8rem rgba(0, 0, 0, 0.18)`): The conversation composer and assistant messages; a shallower version of the same idea.
- **Chassis seat** (`box-shadow: 0 0.8rem 2rem rgba(0, 0, 0, 0.2)`): The fixed top bar only, so content passing beneath it reads as passing beneath.
- **Field focus** (`box-shadow: 0 0.45rem 1.2rem rgba(0, 0, 0, 0.16)`): Added to inputs on `:focus-visible`, under the copper outline.
- **Inset state marks** (`box-shadow: inset 1px 0 var(--accent)`, `inset -0.25rem 0 var(--accent)`, `inset 0 0 0 2px var(--accent)`): Not elevation — these are how copper edges and fills are drawn without a wrapper element.

### Named Rules

**The Ambient-Only Rule.** Every shadow in this system is `0 <y> <blur> rgba(0,0,0,α)` with `α ≤ 0.22` and no x-offset, no spread, no colour. Shadows seat a plane at rest; they are never a hover response and never a hard offset silhouette.

**The Hairline-First Rule.** Reach for a 1px rule and the next plane value before reaching for a shadow. If two regions are distinguishable by tone and a `--rule-strong` hairline, they get no shadow at all.

## Shapes

Squared, machined, low-radius. The radius scale tops out at 0.375rem (`--radius-lg`) and that step is reserved for the largest planes; panels, notices, and dialogs take 0.125rem (`--radius-sm`); controls, inputs, and rails take 0.25rem (`--radius-md`). Anything that behaves like a rail or a row — nav cells, segmented tabs, archive rows, skeleton lines, progress tracks, the writing title and body fields — has `border-radius: 0` outright. The 999px pill exists in the token set for exactly one thing: the webkit scrollbar thumb.

Borders are the primary form device. Everything is 1px: `--rule` inside a group, `--rule-strong` between structural regions, `--control-border` around operable controls. Regions are divided by borders on one side (`border-right` on nav cells and the brand lockup, `border-block` on the year index, `border-top` between conversation messages) rather than by gaps.

The signature geometry is the **calibrated tick strip**: a `repeating-linear-gradient` of 1px marks that runs along a structural edge like graduations on a rule. It appears on the top bar's underside (1.75rem pitch), the page heading's baseline (2.25rem pitch), the entry record's top edge (1.5rem pitch), the writing editor's left edge (vertical, 1.5rem pitch), and the public header and hero (2rem / 2.5rem pitch). It is decorative *geometry*, so it is suppressed entirely under `forced-colors: active`.

### Named Rules

**The Square Plane Rule.** No radius above 0.375rem on any plane, and 0 on anything that reads as a rail, row, or tab. Rounded, floating cards are the anti-reference for this system.

**The Circle-For-Chronology Rule.** `border-radius: 50%` is reserved for chronology and state. It appears twice in the shipped build: the 3.4rem year dial and the 0.5rem status glyph. A circle here means "a point in time" or "a condition", never "an avatar" or "a decorative bullet".

**The Calibrated Edge Rule.** Structural edges may carry a repeating 1px tick strip; content edges may not. Ticks mark where the chassis ends, not where a paragraph ends.

## Components

### Buttons
- **Shape:** Softly squared (`--radius-md`, 0.25rem), 1px `--control-border` stroke, 2.75rem minimum height, `0.65rem 1rem` padding, Condensed 600 at 0.875rem.
- **Default:** Commentary plane fill under a faint `rgba(255,255,255,0.022)` top sheen; bone-white label.
- **Hover:** Border goes bone-white, fill goes `--soft-surface`. Guarded by `@media (hover: hover) and (pointer: fine)` so touch devices never get a stuck hover.
- **Active:** `transform: translateY(1px)`. A press, not a bounce.
- **Focus:** 2px `--accent-text` outline at `outline-offset: 2px`.
- **Accent (`.button--accent`):** Inverted — bone-white fill, black label, with `box-shadow: inset -0.25rem 0 var(--accent)` putting a copper stripe on its right edge. Hover shifts the fill to `--accent-text`. This inversion is the only high-contrast fill in the system, and there is one per view at most.
- **Danger (`.button--danger`):** `--danger-soft` fill, `--danger-border` stroke, `--danger-text` label. Never a solid red fill.
- **Disabled:** Transparent fill, `--rule` border, `--label` text, `opacity: 0.72`, `cursor: not-allowed`.
- **Ghost (`.session-action`):** Borderless, transparent, `--label` icon colour, `--radius-sm`; picks up `--soft-surface` on hover. Used for row-level icon actions.

### Inputs / Fields
- **Style:** 1px `--control-border`, `--radius-md`, commentary-plane fill under an `rgba(255,255,255,0.018)` sheen, 2.75rem min-height, `--space-3` padding, `caret-color: var(--accent-text)`.
- **Focus:** Border becomes `--accent`, plus a 2px `--accent-text` outline at 2px offset and the field-focus shadow. Three signals, one gesture.
- **Placeholder:** `--label` at `opacity: 1` — never a faded ghost.
- **Error:** `.field-error` in `--danger-text` at 0.75rem beneath the field.
- **Bare fields:** The writing title and body strip all chrome (no border, no radius, transparent fill) and inherit the plane — the writing surface is the plane, not a box on it.

### Navigation
- **Style:** Horizontal cells in the 4.75rem bar, each with a 1px `--rule` right border, Condensed 600 at 0.85rem, `--tertiary` at rest, paired with a 0.95rem stroked SVG icon at `stroke-width: 1.45`.
- **Hover:** `--soft-surface` fill, bone-white text (pointer-fine only).
- **Active (`[aria-current="page"]`):** `--accent-soft` wash plus a 2px copper bar that grows from `scaleX(0.2)` to `scaleX(1)` over `--duration-focus` (420ms) on `--ease-out`. The bar is the focus mark travelling to the selected cell.
- **Focus:** Inset outline (`outline-offset: -4px`) so the ring stays inside the cell.
- **Mobile (≤43.75rem):** Bar becomes sticky and stacks brand over nav; cells grow to 3.4rem; the overflow fade cue appears. On detail routes, `.has-mobile-back` swaps the nav band for a single back affordance.
- **Forced colors:** The active cell gets a `2px solid currentColor` inset outline, because the copper wash will not survive.

### Cards / Containers
- **Reading plane** (`.entry-record`, `.report-document`, `.writing-editor`): `--radius-lg`, 1px `--rule`, entry-plane fill with the 112° sheen, plane-seat shadow, `clamp(2rem, 4vw, 4rem)` padding, `min-height: calc(100dvh - var(--bar-height) - var(--space-7))`. Shadow drops and padding tightens to `2rem 1.5rem` on mobile.
- **Apparatus panel** (`.report-rail`, `.writing-ledger`): `--radius-md`, 1px `--rule-strong`, commentary-plane fill with a 135° sheen, `--space-5` padding. Internal groups are separated by `margin-top`/`padding-top` of `--space-5` plus a `--rule` top border — never by a nested box.
- **Notice / dialog / generation state:** `--radius-sm`, commentary plane, tone carried entirely on `border-left-color`.
- **Empty state:** `--radius-lg`, entry plane, with a 4rem copper hairline sitting on its top edge as a registration mark.

### Archive Index (signature)
A dense records table, not a card grid. The container is `--radius-md` with `overflow: hidden` and a `--rule-strong` border; the header row sits on `--chrome` in uppercase Mono at 0.65rem/`0.07em`. Rows are 3.35rem, divided by `--rule`, with `nth-child(even)` carrying a `rgba(255,255,255,0.009)` zebra — nine thousandths of white, just enough to hold the eye across a wide row. Hover lays down the copper wash and reveals a 1px full-height copper bar at the row's left edge. Date and word count are tabular Mono; the title ellipsizes on desktop and wraps on mobile.

### Timeline Year Rail (signature)
The system's defining mechanism. A horizontally scrolling track of year nodes on `grid-auto-columns: minmax(4.5rem, 1fr)`, sitting on the entry plane between two `--rule-strong` hairlines. A 1px baseline runs behind the nodes and draws itself once on load (`timeline-line-reveal`, `scaleX(0 → 1)`, 420ms).

Each node is a 3.4rem circular dial: a `repeating-conic-gradient` of 1px graduations every 15° behind a `radial-gradient` core, with the year's entry count in tabular Mono at its centre and the year label beneath in Mono. Selecting a year turns the dial's ring copper, its count `--accent-text`, and rotates the whole dial `15deg` — exactly one graduation — while a counter-rotation of `-15deg` on the inner `<b>` keeps the number upright and perfectly legible. That is the whole gesture: one click advances the mechanism by one calibrated step and the reading stays readable.

### Status Mark
A 0.5rem circle with a 1px border beside tabular Mono text. Empty ring with a `--muted` border means pending; `inset 0 0 0 2px var(--accent)` means done; a `--warn` border pulsing at 1.2s means generating; `inset 0 0 0 2px var(--danger-text)` means failed. The glyph carries `forced-color-adjust: auto` so the OS repaints it in high contrast.

### Progress & Density Readouts
Progress is a 2px `--rule` track with a copper span scaled by a `data-progress-bucket` attribute in ten discrete steps (`scaleX(0.1)`…`scaleX(1)`), transitioning over 420ms. Report density uses the same ten-bucket approach as widths. Buckets, not continuous values — the instrument reports in graduations.

### Motion
- **Tokens:** `--duration-fast` 150ms, `--duration-default` 260ms, `--duration-focus` 420ms; `--ease-out` `cubic-bezier(0.16, 1, 0.3, 1)`, `--ease-in-out` `cubic-bezier(0.65, 0, 0.35, 1)`.
- **`focus-resolve`** (260–420ms, `--ease-out`): The signature transition. A panel arrives by resolving — `opacity 0.62 → 1`, `blur(0.2rem) → none`, `clip-path: inset(0 2% 0 2%) → inset(0)`. Used for entry panels and confirmation dialogs. It reads as an optic pulling into focus, not as a slide.
- **Travelling marks** (420ms, `--ease-out`): The nav underline, the segmented-tab thumb, the year dial rotation, the progress span.
- **Live-state pulses:** `status-pulse` and `skeleton-pulse` (opacity to 0.35 / 0.45). These loop only while real work is happening and stop when it ends.
- **Reduced motion:** A global `@media (prefers-reduced-motion: reduce)` block forces `animation-duration`, `transition-duration` to `0.01ms` and `scroll-behavior: auto`, in every stylesheet in the build. The public site additionally checks the query in JS before running its reveal behaviour.

### Named Rules

**The Focus-Resolve Rule.** Panels resolve into focus; they do not slide, fade in from nothing, or scale up. `focus-resolve` is the arrival animation for this system.

**The State-Only Motion Rule.** Motion is permitted for exactly five events: focus, selection, streaming, navigation, and state transition. Nothing animates on load for effect, and nothing loops unless it is reporting live work.

**The Ten-Bucket Rule.** Quantities render in ten discrete steps via a `data-*` attribute, never as an inline continuous style. The instrument reports graduations, and the CSS stays free of injected values.

## Do's and Don'ts

### Do:
- **Do** spend copper (`#b78a68`) only as a mark — a 1px edge, a 2px underline, a ring, a filled track, or a 14%-alpha wash — and use `#ddb99f` whenever copper has to be read as text or a focus ring.
- **Do** set panel tone by recolouring `border-left-color` alone (copper / brass / oxide / muted), leaving the fill, radius, and other three borders untouched.
- **Do** render every changeable figure in IBM Plex Mono with `font-variant-numeric: tabular-nums`, at label or readout scale (0.6875–0.75rem).
- **Do** keep the three faces in their lanes: Condensed for headings and controls, Sans for prose, Mono for measurement.
- **Do** build depth from the four-step plane ladder (`#0c0d0d` → `#101212` → `#131616` → `#181b1b`) and 1px hairlines before adding any shadow.
- **Do** cap reading measure at 46–52rem inside planes that themselves run full width.
- **Do** keep navigation horizontal at every breakpoint, and mark horizontal overflow with the sticky gradient fade terminated by a 1px copper edge.
- **Do** guard hover states with `@media (hover: hover) and (pointer: fine)` and give every interactive target a 2.75rem minimum under `@media (pointer: coarse)`.
- **Do** ship a `forced-colors: active` branch for anything whose meaning is carried by colour or by a decorative strip: suppress the tick strips, set `forced-color-adjust: auto` on state marks, and give the active nav cell a `currentColor` outline.
- **Do** express quantities in ten discrete `data-*` buckets rather than injecting inline percentage styles.

### Don't:
- **Don't** use copper as a resting surface fill, a body-text colour, or a gradient. One accent, spent on state only.
- **Don't** promote a number to heading scale. No hero metrics, no oversized counters, no stat blocks that outrank the prose they describe — the largest figure in this system is 0.75rem.
- **Don't** place a decorative kicker or eyebrow above a heading. The `.page-eyebrow` slot exists for a literal machine readout (an HTTP status code) and for nothing else; a mono label above a headline that only restates the section is not part of this system.
- **Don't** exceed `--radius-lg` (0.375rem) on any plane, and don't round rails, rows, tabs, or tracks at all. `--radius-pill` belongs to the scrollbar thumb.
- **Don't** add hard-offset, spread, or coloured shadows, and don't introduce shadow on hover. Shadows are ambient, black, zero-x-offset, and `α ≤ 0.22`.
- **Don't** replace the archive table with a card grid, or trade tabular density for whitespace on mobile — reflow the columns instead.
- **Don't** collapse primary navigation into a hamburger or a drawer, and don't turn a sticky rail into a modal.
- **Don't** animate anything that is not real focus, selection, streaming, navigation, or a state transition; no ambient loops, no parallax, no scroll-driven decoration in the application.
- **Don't** use icon fonts or emoji. Icons come from the inline SVG sprite as stroked 24-unit paths at `stroke-width: 1.45`, `fill: none`, `stroke: currentColor`.
- **Don't** rely on a system or webfont-CDN display face. All three faces are self-hosted woff2 with `font-display: swap` and `font-synthesis: none`.
- **Don't** author new rules against `--accent-teal`, `--accent-teal-text`, or `--accent-teal-soft`. They are back-compatibility aliases that resolve to the copper tokens; new work targets `--accent` / `--accent-text` / `--accent-soft` directly.
