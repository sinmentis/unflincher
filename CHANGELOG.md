# Changelog

All notable changes to this project are documented here. This project follows semantic versioning.

## Unreleased

## 0.4.0 (2026-12-25)

- Gave the application a new material and one living line of light. It connects a quotation to its
  sentence and opens into a spectrum where it enters the glass analysis pane, becomes the wellbeing
  curve, trembles while a reply is being written, and is the caret on the Write page. It carries on
  from one page to the next. The layout has not changed.
- Following a quotation from another entry on a wide screen now opens that day in the journal column,
  with the analysis still beside it. Escape goes back.
- The strip under an entry shows every entry as its own bar. Point at one for its title and date, and
  click to open it.
- Pointing at the wellbeing curve reads out any month.
- The interface grows gently with the window, so its text stays readable on a 4K screen without
  becoming large.
- Chinese text uses a bundled Noto Sans SC on systems without PingFang SC.
- With reduced motion nothing animates. Without WebGL every page keeps a plain form.
- The public demo runs the same light on its fictional journal, and its Write page takes words, which
  are never stored or sent.
- The public pages explain how to trace a quotation, answer two more questions about analyzing a
  journal with AI, and give the demo a short guide.
- Pages ask for their stylesheets and scripts by build, so a browser or proxy that kept the last
  build's files no longer mixes them with a new page.
- Tables in reflections, reports, and Conversations are shown as tables. A reflection that opens with a
  long paragraph no longer sets all of it in large type.
- A saved model that GitHub Copilot no longer offers is now reported as unavailable, with a request to
  choose another one, instead of as a temporary problem with the model list. Prompt Workshop shows
  this as soon as it opens.
- When the model list cannot be loaded, the message points to the token and the network, and the
  server log records the cause.
- New installations and the deployment probe default to `claude-sonnet-5.6`, because GitHub Copilot
  retired `claude-sonnet-4.6`. Set `UNFLINCHER_LLM_MODEL` in an existing unit to a model your plan
  offers. The model saved in Prompt Workshop is not changed.

## 0.3.0 (2026-12-24)

- Rebuilt the public landing page and demo in the application's design. The demo is styled by the
  application's own rules, connects quotations to their sentences, and lets you switch Perspectives.
- Rewrote the public titles, descriptions, and structured data, added a 404 page, and replaced the
  public screenshots with sharper files that load only when they are needed.
- Redesigned the application. An entry and its reflection now sit side by side, and each quotation in
  a reflection is connected to the sentence it came from. Quotations from other entries open that
  entry in place.
- Home opens the newest entry. The Timeline moved to `/archive`, and Ctrl or Cmd+K finds an entry by
  title, text, or date from any page.
- The Life Report opens with a one-sentence conclusion, shows wellbeing over time, and places the
  quoted passages beside each pattern. Existing reports keep their text and show a conclusion after
  the next generation.
- Reflections and Life Reports are now asked to quote the journal word for word. This changes the
  request format: finish or regenerate failed batch items from an earlier version.
- An Entry Reflection can be written from another Perspective without changing the active one
  (ADR 0002).
- Write has a second action that saves the entry and starts its reflection.
- Every page shows the running version beside the Unflincher name. On a release image, hovering over
  it also shows the commit. The public landing page shows the release version in its footer.
- Fixed the order of entries written on the same day. Each entry now keeps the writer's local time,
  so an Entry Reflection cannot see an entry written later that day.
- A model reply with no text, or one that was cut off by a length limit, a content filter, or an
  abort, is now a failure. It is no longer stored as a finished reflection, reply, or Life Report.
- A Life Report or Conversation reply is finished and saved even if its page is closed or the
  connection drops. Returning to the page shows that it is still running, or why it failed.
- An answer that the model restarts after a lost connection no longer contains its first part twice.
- The Copilot runtime no longer keeps journal text after a request, and can no longer summarize a
  request that nearly fills the context window.
- A Copilot runtime that crashes or stops answering is replaced without restarting the server.
- Usage limits and rejected sign-ins have their own messages.
- The Life Report and Conversation task instructions are now English and ask for your language. This
  changes the request format: finish or regenerate failed batch items from an earlier version.
- Resending a failed Conversation message continues the same turn and the same Conversation. The
  message appears at once and returns to the composer if the reply fails.
- Repeating an archive import adds only new entries. A row without a usable date stops the import
  before anything is written.
- Regenerating a large Journal Archive no longer blocks other requests while it is prepared.
- Reopening Prompt Workshop shows a batch that is still running or has failed items to retry.
- Entries without a title show their opening words. Record times use the reader's time zone. The
  chosen language is remembered for a year.
- Added a Content-Security-Policy and related response headers.
- Pinned the dependency versions used by CI and the container image, and packaged the templates and
  static files with the application.
- Fixed the Cloudflare Access bootstrap script, which did not send its API token.

## 0.2.0 (2026-07-16)

- Repositioned Unflincher as an evidence-grounded AI reflection partner for people with years of
  journal entries.
- Added Companion, Coach, Challenger, and Analyst Perspective presets, plus preserved Custom
  instructions. Analyst is the default only for a new database.
- Renamed user-facing commentary and chat surfaces to Entry Reflection and Conversations while
  preserving stable routes and existing generated content.
- Rebuilt Prompt Workshop around Perspective choice, instruction tuning, one-entry preview, and
  explicit apply behavior.
- Added data-derived onboarding for empty and imported Journal Archives.
- Added exact request preflight against published model limits. Oversized requests fail clearly and
  never silently drop older archive entries or Conversation history.
- Added ordered archive snapshots, request fingerprints, exclusive generation leases, safer retry
  and recovery behavior, and a maintenance gate for controlled deployment.
- Added fail-locked v0.1 bootstrap, immutable image identity, exact-image deployment, verified
  rollback tags, offline backup drills, and revision-aware health checks.
- Rebuilt the fictional public demo and landing page around dated Entry References, Perspectives,
  Conversation, accurate data-flow disclosures, and the non-therapy boundary.
- Added visible FAQ content with matching structured data, factual application features,
  `llms.txt`, sitemap dates, and expanded public-copy auditing.

## 0.1.0 (2026-07-15)

- First source-available release.
- Private application crawler defenses: a noindex meta tag, an X-Robots-Tag response header, and a
  disallow-all robots.txt behind Cloudflare Access.
- Public GitHub Pages site with a five-view static demo on fictional data.
- Community documentation: security policy, contributing guide, code of conduct, and templates.
