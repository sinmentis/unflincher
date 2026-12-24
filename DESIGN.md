---
name: Unflincher
description: Your journal on black, and a precise second reading of it on the one raised plane.
colors:
  bg: "#08090a"
  panel: "#111215"
  panel-top: "#131519"
  panel-bottom: "#0d0e10"
  raised: "#1a1c21"
  hover: "#23262e"
  rule: "#212328"
  rule-strong: "#33363e"
  edge: "#3a3e49"
  edge-lit: "#454b66"
  text: "#f3f4f6"
  prose: "#dfe1e6"
  secondary: "#c2c5cc"
  tertiary: "#989da7"
  dimmed: "#7f848f"
  accent: "#8ea0ff"
  accent-text: "#b9c4ff"
  accent-line: "#6271c9"
  action: "#eceef2"
  warn: "#e3b46c"
  danger-text: "#ffaaa0"
  danger-border: "#7a4640"
typography:
  statement:
    fontSize: "clamp(2.5rem, 5.4vw, 6.25rem)"
    fontWeight: 600
    lineHeight: 1.12
    letterSpacing: "-0.035em"
  title:
    fontSize: "clamp(2.5rem, 4.4vw, 5.25rem)"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.03em"
  lead:
    fontSize: "clamp(1.5rem, 1.9vw, 2.125rem)"
    fontWeight: 500
    lineHeight: 1.6
  reading:
    fontSize: "1.25rem"
    fontWeight: 400
    lineHeight: "1.75, or 2 in Chinese, Japanese, and Korean"
  control:
    fontSize: "0.875rem"
    fontWeight: 600
rounded:
  sm: "0.375rem"
  md: "0.5rem"
  lg: "0.8125rem"
  xl: "1rem"
---

# Design System: Unflincher

This describes the application in `src/unflincher` and the public site in `site/`. The demo is styled
by the application's own rules: `tools/build_demo_css.py` writes them to `site/assets/css/app.css`,
which also supplies the site's tokens, and copies the two scripts that draw the connector and the curve.

## Overview

The two things worth looking at are the journal and the analysis. Everything else steps back. The
journal has no box: its words sit on the black page. The analysis is the only raised surface, lit
from above, because it is the part that was made for the reader. A thin line connects a quotation in
the analysis to the sentence it came from, and the panel is lit where the line arrives. That line is
the signature of the product: every reading can be traced to the owner's own words.

Lists, dates, and the archive are ways back to an entry. They live in a dialog (Ctrl or Cmd+K) and in
a quiet strip under the entry, never in a permanent sidebar.

## Rules

**Analysis is the raised plane.** The periwinkle glow and the lit top edge belong to generated
reading: the reflection panel, the first-steps panel, and the instructions that produce it. Do not
put journal text in a card.

**Periwinkle means evidence.** `--accent` marks quotations, their connector, the wellbeing line,
live generation, the selected Perspective, and keyboard focus. It never fills a button. Primary
actions are near-white (`--action`), at most one per view.

**Say the conclusion first.** The first paragraph of a reflection is set as the lead. The Life
Report's page heading is its conclusion, not the words "Life Report". A report without one falls
back to the page name.

**Quote only what is there.** A quotation is linked only when an entry contains it word for word. An
unmatched quotation stays plain text. A reflection never links to a later entry. Wherever a passage
is shown as evidence, its quoted words are lit and the words around them in the journal are not.

**Numbers stay honest.** The wellbeing curve shows monthly averages, spans at least 24 points
vertically so a flat year looks flat, needs four months of scores, and says that the numbers are
estimates and not a diagnosis.

## Type

Two self-hosted variable families: Inter Tight for Latin and Cyrillic, and Noto Sans SC for Chinese
where PingFang SC is not installed. Noto Sans SC comes in 97 slices, and a browser downloads only the
ones a page needs. Japanese and Korean use the reader's system face, chosen with `:lang()` because the
same characters have different forms in each. Hierarchy comes from size and weight. There are no uppercase labels and no
monospaced readouts. Changing figures use `tabular-nums`.

Reading columns are 42rem for the journal, 45rem for the analysis, and 47.5rem for writing and
Conversations.

## Layout

The page is one screen: a 3.75rem top bar, then panes that scroll on their own. The top bar has the
brand at the left, the three places to read in the middle, and the actions at the right.

Every size is in rem and the root size grows with the window, limited by its shorter side: 16px up to
1920x1080, 20px at 2560x1440, 28px at 3840x2160. A 4K screen shows the same composition larger, not
small text in the middle of an empty page.

- **Entry:** journal and analysis in two equal columns, a composer fixed at the foot of the
  analysis, and the year strip below both.
- **Life Report:** the conclusion, its coverage, and a curve from edge to edge fill the first screen, then one section per pattern with its quotations
  beside it. Earlier versions come last.
- **Conversations:** one column. When a reply quotes the journal, the passages stand beside it, or below
  it on a narrow window.
- **Write:** one centred column without the navigation.
- **Prompt Workshop:** Perspectives and settings at the left, instructions and preview at the right.

Below 56rem the columns stack in source order and the page scrolls as one document. The connector
line is replaced by the matching highlights: selecting a quotation scrolls to its sentence.

## Surfaces and shape

A surface is drawn with an inset hairline and a slightly brighter top edge (`--edge-shadow`). Drop
shadows belong to dialogs, menus, and the analysis panel. Radii run from 0.375rem on small controls
to 1rem on panes. Failed and busy states change the surface's outline and text colour and always say
what happened in words.

## Motion

150ms for hover and press, 260ms for highlights, 420ms for dialogs, all on
`cubic-bezier(0.16, 1, 0.3, 1)`. Every quotation has a faint connector. The selected one
draws itself once in 620ms, a spark runs along it, and the light on the panel moves to its end. While
a passage is pointed at, the words around it dim. A quotation from another entry leads to its place in
the year strip. The curve draws itself once and follows the pointer month by month. Between pages the
bar and the two panes stay in place and their contents cross-fade. Nothing else moves unless work is in
progress.

## Accessibility

- Text pairings meet WCAG AA, checked by `tests/test_ui_contracts.py`.
- Both entry panes take keyboard focus so they can be scrolled. Quotations and curve points are
  reachable with Tab. Left and right arrows change entry unless the reader is typing.
- The curve can be read month by month with the arrow keys, and Enter opens the entry.
- Reduced motion removes the line drawing, page transitions, and smooth scrolling. Forced colours restore borders.
- Touch targets are at least 2.75rem.
- Without scripts, the finder link opens the archive page, quotations stay readable, and curve
  points link to their entries.

## Constraints

- The Content-Security-Policy forbids inline styles and scripts. Server-rendered charts use SVG
  attributes, and bars use `data-*` buckets.
- Every interface string exists in all nine catalogs. Labels must fit in German and Russian.
