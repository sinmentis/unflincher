# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Unflincher is optimized exclusively for its owner, using a private, single-user, self-hosted
deployment. It does not need to trade the owner's workflow for generic multi-user conventions or
broader market appeal.

## Product Purpose

Unflincher helps its owner understand a long-running Journal Archive from three equally important
angles:

- write and navigate entries as an ongoing personal practice;
- find recurring patterns, changes, contradictions, and goals through Entry Reflections and Life
  Reports;
- challenge, extend, or reframe those interpretations in Conversation.

Success means the archive becomes easier to revisit and reason about without flattening chronology,
discarding context, or presenting AI interpretation as unquestionable truth.

## Positioning

Unflincher is an evidence-grounded AI Reflection Partner. It reads across years of journal entries,
ties interpretations back to dated Entry References, preserves as-of chronology for Entry
Reflections, and keeps every reading open to challenge in Conversation.

## Operating Context

- The owner uses a private web application on both desktop and mobile.
- Existing entries can be imported from an untouched Douban diary Excel export through the command
  line. New entries are written in the application.
- Timeline, Entry Reflection, Life Report, Conversation, Write, and Prompt Workshop are recurring
  parts of one personal reflection practice.
- One globally active Perspective shapes future generation without rewriting historical output. A
  single Entry Reflection can be written from another preset.
- GitHub Copilot is the only model integration.
- An internet-reachable deployment sits behind Cloudflare Access. Journal content is stored in a
  local SQLite database.

## Capabilities and Constraints

- Preserve the existing information architecture, workflows, routes, and business logic through the
  redesign.
- Keep writing and archive navigation, pattern analysis, and reflective Conversation equally
  prominent. None is a secondary product mode.
- Keep all nine interface translation catalogs in exact key parity. Entries, instructions, and
  generated text retain their authored language.
- Entry Reflections never receive entries later than the target entry in canonical chronology.
- Model requests fail clearly when they exceed context limits. They never silently truncate,
  summarize, sample, or omit older archive or Conversation content.
- Entry References identify supporting dated entries but are not independently verified citations.
- The product remains single-user and self-hosted, with no account system or multi-tenancy.
- The product is not therapy, does not diagnose or treat, and does not impersonate a licensed
  professional.
- The project is source available for noncommercial use under PolyForm Noncommercial 1.0.0.

## Brand Commitments

- Keep the Unflincher name and its direct, precise, emotionally respectful voice.
- The redesigned interface should use purposeful animation and unexpected component design while
  preserving every existing task and interaction path.
- The visual character should feel quiet, precise, and sophisticated. Richness comes from
  proportion, typography, material edges, and short state-driven transitions rather than
  saturation, ornament, or continuous motion.
- Public copy stays English-only and avoids emoji, em dashes, en dashes, and inaccurate licensing
  claims.

## Evidence on Hand

- The production interface is implemented in `src/unflincher/templates/` and
  `src/unflincher/static/`.
- Fictional product screenshots for Timeline, Entry Reflection, Life Report, Conversation, Write,
  and Prompt Workshop live in `site/assets/images/`.
- The public fictional demo lives in `site/demo/` and provides no model calls, tracking, cookies,
  storage, or writable operations.
- There are no confirmed testimonials, customer logos, independent benchmarks, or clinical claims.
  Future work must not fabricate them.

## Product Principles

1. Treat writing, pattern finding, and dialogue as equal parts of one reflection practice.
2. Make every interpretation traceable, challengeable, and clearly distinct from fact.
3. Preserve chronology and complete context rather than manufacturing confidence through omission.
4. Optimize for the owner's private, sustained use rather than engagement metrics or generic
   platform conventions.
5. Keep powerful controls understandable and reversible, especially when generation changes stored
   output.

## Accessibility & Inclusion

The web interface must remain fully usable on desktop and mobile, at 200% browser zoom, with
keyboard-only operation and visible focus. It must meet WCAG 2.2 AA and provide a reduced-motion
alternative for every animation.
