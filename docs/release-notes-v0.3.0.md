# Release notes: v0.3.0

Prepared: 2026-12-24.

v0.3.0 puts the journal and its analysis side by side. It also fixes defects in ordering, generation,
and recovery that were found in a full audit of the repository.

## Reading

- An entry and its Entry Reflection share one screen. A line connects each quotation in the reflection
  to the sentence it came from. A quotation from an earlier entry opens that entry in place.
- A quotation is connected only when an entry contains it word for word. Anything else stays plain
  text.
- The Life Report opens with a one-sentence conclusion, shows wellbeing over time, and places quoted
  passages beside each pattern. The wellbeing numbers are estimates, not a diagnosis.
- Home opens the newest entry. The Timeline is at `/archive`, and Ctrl or Cmd+K finds an entry by title,
  text, or date from any page.
- One Entry Reflection can be written from another Perspective without changing the active one.
- Write can save an entry and start its reflection in one step.
- Every page shows the running version.

## Reliability

- Entries written on the same day keep their order, so an Entry Reflection cannot see a later one.
- An empty, cut-off, filtered, or aborted answer is a failure and is never stored as a finished one.
- A Life Report or Conversation reply that has started is finished and saved even if the page is
  closed.
- A Copilot runtime that stops answering is replaced without restarting the server. It keeps no
  journal text after a request.
- Repeating an archive import adds only new entries.

The complete list is in the [changelog](../CHANGELOG.md).

## Upgrade from v0.2

There is no schema migration. Use the routine procedure in [deployment.md](deployment.md). An
existing v0.1 database must first follow [upgrade-v0.2.md](upgrade-v0.2.md).

- The request format changed. Before upgrading, finish or retry any batch with failed items. Failed
  items from v0.2 cannot be retried afterwards and need a new batch.
- Existing reflections and reports are kept. An older reflection is connected to the entry only where
  it already quotes it word for word, and an older report has no conclusion until the next one is
  generated.
- Entries already stored on the same day may keep a wrong order, because their local time was never
  recorded.

## Not yet verified

- Reflections and reports from a real Copilot model with the new instructions.
- Safari, Firefox, and a physical phone.

## Privacy and product boundary

What each feature sends has not changed. Entries, prompts, generated output, and Conversation history
stay in local SQLite, and GitHub Copilot is the only model integration. Unflincher is not therapy and
does not diagnose or treat.

## License

Source available for noncommercial use under PolyForm Noncommercial 1.0.0. Commercial use requires a
separate license.
