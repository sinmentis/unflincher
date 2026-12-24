# Release notes: v0.4.0

Prepared: 2026-12-25.

v0.4.0 keeps the layout of v0.3.0 and gives it a new material: a dark room, a pane of glass for the
analysis, and one living line of light that shows where each reading comes from.

## The line

- It connects a quotation in a reflection to your sentence, and opens into a spectrum where it enters
  the glass.
- It becomes the wellbeing curve in the Life Report, trembles while a reply is being written, and is
  the caret on the Write page. It carries on from one page to the next.

## Reading

- Select a quotation from an earlier entry and that day opens beside the analysis. Escape goes back.
- The strip under an entry has one bar for every entry. Point at one for its title and date, and click
  to open it.
- Pointing at the wellbeing curve reads out any month.
- The whole interface grows with the window, up to a full 4K screen.
- Chinese text uses a bundled Noto Sans SC on systems without PingFang SC.

With reduced motion nothing animates. Without WebGL every page keeps a plain form.

The complete list is in the [changelog](../CHANGELOG.md).

## Upgrade

There is no schema migration and no change to what is sent to the model. Use the routine procedure in
[deployment.md](deployment.md). From v0.2, first read the upgrade section of the
[v0.3.0 notes](release-notes-v0.3.0.md#upgrade-from-v02): its request format change applies here too.
v0.3.0 was not published as a separate release.

## Not yet verified

- Reflections and reports from a real Copilot model with the instructions added in v0.3.0.
- Safari, Firefox, a physical phone, and a range of graphics cards.

## Privacy and product boundary

Entries, prompts, generated output, and Conversation history stay in local SQLite, and GitHub Copilot
is the only model integration. Unflincher is not therapy and does not diagnose or treat.

## License

Source available for noncommercial use under PolyForm Noncommercial 1.0.0. Commercial use requires a
separate license.
