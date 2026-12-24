---
name: Unflincher
description: Your journal in a dark room, a second reading of it on glass, and one line of light between them.
colors:
  bg: "#060607"
  panel: "#111113"
  panel-top: "#151517"
  panel-bottom: "#0c0c0e"
  raised: "#1a1b1e"
  hover: "#222326"
  text: "#f4f4f3"
  prose: "#d9dadb"
  secondary: "#b4b6ba"
  tertiary: "#999ca3"
  dimmed: "#7b7e85"
  accent: "#f4f4f3"
  accent-text: "#ffffff"
  action: "#f0f0f1"
  warn: "#e3b46c"
  danger-text: "#ffaaa0"
  danger-border: "#7a4640"
typography:
  statement:
    fontSize: "clamp(2rem, 3.6vw, 3.375rem)"
    fontWeight: 300
    lineHeight: 1.18
    letterSpacing: "-0.03em"
  title:
    fontSize: "clamp(1.875rem, 2.6vw, 2.5rem)"
    fontWeight: 300
    lineHeight: 1.2
    letterSpacing: "-0.02em"
  lead:
    fontSize: "clamp(1.1875rem, 1.4vw, 1.3125rem)"
    fontWeight: 500
    lineHeight: 1.7
  reading:
    fontSize: "1.0625rem"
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
which also supplies the site's tokens.

## Overview

The two things worth looking at are the journal and the analysis. Everything else steps back. The
journal has no box: its words lie in a dark room. The analysis is a pane of glass, because it is the
part that was made for the reader. One line of light connects a quotation in the analysis to the
sentence it came from, and opens into its spectrum where it enters the glass. That line is the
signature of the product: every reading can be traced to the owner's own words.

Lists, dates, and the archive are ways back to an entry. They live in a dialog (Ctrl or Cmd+K) and in
a quiet strip under the entry, never in a permanent sidebar.

## Rules

**Analysis is glass.** The translucent pane and its lit edge belong to generated reading: the
reflection panel, the first-steps panel, and the instructions that produce it. Do not put journal
text in a card.

**There is one line, and it always means something.** It never decorates. On each page it does the
one job that page has: it ties a quotation to its sentence, it is the wellbeing curve, it trembles
while a reply is being written, it is the caret on the Write page, it rests under the heading of a
list. It travels between those shapes, and from one page to the next, instead of being redrawn.

**The palette is neutral.** Surfaces are white at a low opacity over near-black. Colour appears only
where light would make it: in the spectrum inside the glass, and in the warmth of a wellbeing score,
from ice blue when it is low to champagne when it is high. Primary actions are near-white
(`--action-fill`), at most one per view.

**Say the conclusion first.** The first paragraph of a reflection is set as the lead. The Life
Report's page heading is its conclusion, not the words "Life Report". A report without one falls
back to the page name.

**Quote only what is there.** A quotation is linked only when an entry contains it word for word. An
unmatched quotation stays plain text. A reflection never links to a later entry.

**Numbers stay honest.** The wellbeing curve shows monthly averages, spans at least 24 points
vertically so a flat year looks flat, needs four months of scores, and says that the numbers are
estimates and not a diagnosis.

## Type

Inter Tight, variable, self-hosted for Latin and Cyrillic, and Noto Sans SC for Chinese where the
system has no PingFang SC, so light headings stay light on Windows. Japanese and Korean use the
reader's system face, chosen with `:lang()` because the same characters have different forms in each.
Large type is light (300). Hierarchy comes from size. There are no uppercase labels and no
monospaced readouts. Changing figures use `tabular-nums`.

Reading columns are 40rem for the journal, 42.5rem for the analysis, and 47.5rem for writing and
Conversations.

## Layout

Every size is in rem, and the root size grows with the window, limited by its shorter side, at a third
of its pace: 16px at 1920x1080, 18px at 2560x1440, 22px at 3840x2160. Text stays readable on a 4K
screen without becoming large. The page is one
screen: a 3.75rem top bar, then panes that scroll on their own. The top bar has the
brand at the left, the three places to read in the middle, and the actions at the right.

- **Entry:** journal and analysis in two equal columns, a composer fixed at the foot of the
  analysis, and the year strip below both.
- **Life Report:** conclusion, coverage, curve, then one section per pattern with its quotations
  beside it. Earlier versions come last.
- **Conversations and Write:** one centred column. Write hides the navigation.
- **Prompt Workshop:** Perspectives and settings at the left, instructions and preview at the right.

Below 56rem the columns stack in source order and the page scrolls as one document. The line then runs
down the left margin, and selecting a quotation scrolls to its sentence.

## Surfaces and shape

A surface is a translucent gradient (`--glass`) with an inset hairline and a brighter top edge
(`--edge-shadow`). The analysis pane's edge also brightens under the pointer and where the line enters.
Drop shadows belong to dialogs, menus, and glass. Radii run from 0.375rem on small controls
to 1rem on panes. Failed and busy states change the surface's outline and text colour and always say
what happened in words.

## Motion

150ms for hover and press, 260ms for highlights, 420ms for dialogs, all on
`cubic-bezier(0.16, 1, 0.3, 1)`.

- **Arrival.** A title rises word by word, or character by character in Chinese, Japanese, and Korean.
  The analysis lands a character at a time in at most 3.2 seconds, then becomes plain text again. After
  a reply is sent the page returns without any of this.
- **The line.** It moves like a taut string: quick, with one small overshoot, and it gives way to the
  pointer. It holds still where it underlines words.
- **Tracing.** Pointing at a quotation dims everything but the two connected passages. Following one to
  another entry changes only the journal column, and Escape goes back.
- **The curve.** Pointing at it reads out any month.

`static/js/light.js` draws the room and the line with WebGL. `scene.js` reads the page and says where
the line belongs. `strip.js` draws the year strip, one bar for each entry. `motion.css` holds every
animation. After 20 seconds without input the light drops to 15 frames a second.

## Accessibility

- Text pairings meet WCAG AA, checked by `tests/test_ui_contracts.py`.
- Both entry panes take keyboard focus so they can be scrolled. Quotations and curve points are
  reachable with Tab. Left and right arrows change entry unless the reader is typing.
- With reduced motion the line still connects, but it takes its place at once and nothing arrives,
  sways, or dims slowly. Forced colours restore borders and remove the glow.
- Without WebGL, quotations keep their underlines, and the curve and the caret their plain form
  (`.has-light` marks the difference).
- Touch targets are at least 2.75rem.
- Without scripts, the finder link opens the archive page, quotations stay readable, and curve
  points link to their entries.

## Constraints

- The Content-Security-Policy forbids inline styles and scripts. Server-rendered charts use SVG
  attributes, and bars use `data-*` buckets.
- Every interface string exists in all nine catalogs. Labels must fit in German and Russian.
