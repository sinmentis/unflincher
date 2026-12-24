# Implementation report

This describes the changes made for the findings in the [audit report](AUDIT_REPORT.md), against
baseline commit `bec8097`. Finding IDs in parentheses lead to the evidence.

## Outcome

All findings are fixed except PERF-2, which is only partly improved. The full suite went from 10
failed and 981 passed to 1,065 passed. No route, database schema, or stored value was changed, so an existing
database opens as before.

## What changed

### Correctness of the archive

- **Same-day order (DATA-1).** The Write page sends the writer's timestamp with its UTC offset, and
  the entry keeps that local time. Requests without it still work and use UTC, as before.
- **Import (DATA-4, DATA-5).** Rows that an earlier import added are skipped. Rows are never compared
  within one file, so an export cannot lose an entry. A bad date, a wrong sheet, or an unreadable file
  stops the import with the row or reason named, before anything is written.
- **Blank and double saves (DATA-2, UX-11).** Blank entries are refused in the browser and on the
  server. The form stays locked after a successful save.
- **Report history (DATA-3).** Ordered by ID, the same rule that picks the current report.

### Failure behavior

- **Empty replies (REL-1).** A reply with no visible text raises `EmptyCompletionError`, so every
  generation path treats it as a failure and the previous result stays current.
- **Failed Conversation turns (REL-2, REL-3, UX-4).** The message appears in the thread at once. If
  the reply fails, it returns to the composer unless something new was typed. The server announces a
  new Conversation's ID first, and an identical unanswered message is continued instead of stored
  again.
- **Lease cleanup (REL-5).** Cleanup now surrounds the whole streaming response. The earlier
  background task was skipped when the first send failed.
- **Slow titles (REL-4).** A finished reply waits at most five seconds for its title.
- **Archive-wide requests on an empty archive (FUNC-2)** are refused, and their buttons are disabled.

### Copilot SDK

- **Nothing stays behind (SDK-1, SDK-8).** Every session turns off the runtime's shared store, memory,
  and telemetry. The application chooses the session ID, so it can delete the session even when its
  creation never returned. If the runtime died, its replacement deletes what was left.
- **Only complete answers count (SDK-2, SDK-3, SDK-4).** Text that the runtime starts over is replaced
  on the page and in what is stored. A length limit, content filter, abort, or compaction is a failure.
- **A bad runtime is replaced (SDK-5, SDK-6, SDK-7).** Every call has a time limit. A runtime that dies
  or stays silent is stopped, or killed, and the request is tried once more if nothing was shown yet.
- **Task instructions (SDK-11)** for the Life Report and Conversations are English and ask for the
  owner's language.

### Unattended generation (REL-6)

`routes/generation.py` runs the Life Report and all Conversation replies as server tasks. The browser
only follows. After a lost connection it waits for the server to finish instead of reporting a failure.
A page opened meanwhile shows that a reply is being written and refreshes when it is done. If it
failed, the page says why and puts the message back in the composer. The Prompt Workshop preview still
stops when its page closes, because it stores nothing.

### Interface

- Conversations open at the latest question, and a new Life Report appears above the current one
  (UX-12). The thread can be scrolled with the keyboard (UX-13).

- Untitled entries show their opening words (UX-1).
- Message, Conversation, and report times use the reader's time zone (UX-5). Entry dates never shift.
- Prompt Workshop shows a running or partly failed batch when opened again (UX-10).
- Busy and maintenance refusals have their own messages in all nine languages (UX-9).
- Enter that accepts an input-method candidate in Safari no longer sends (UX-6).
- Drafts are saved when leaving the page (UX-7), language is remembered for a year (UX-3), the
  recency note never goes negative (UX-2), and preview options show dates (UX-8).

### Security

- Every response carries a Content-Security-Policy that allows no inline or remote script, plus
  framing, sniffing, referrer, and cache headers (SEC-1). Remote images stay allowed because imported
  entries may contain them.
- The Access signing-key lookup runs in a thread (SEC-2).
- FastAPI's unused schema and documentation routes are disabled.

### Build and operations

- `constraints.txt` pins what CI and the image install (OPS-2). `pyproject.toml` keeps its ranges.
- Templates and static files ship in the wheel and are found relative to the package (OPS-3).
- The Cloudflare Access bootstrap sends its token (OPS-1).

## Design decisions

- **Continue a turn instead of deleting it.** Removing the stored message after a failure could lose
  it if the process died in between. Matching the last unanswered turn needs no schema change, and the
  thread's lease already prevents a race.
- **Yield instead of using a thread for batch preparation.** The single SQLite connection belongs to
  the event loop. The existing snapshot comparison already catches entries added meanwhile.
- **Convert times in the browser.** The server cannot know the reader's time zone, and a setting would
  be one more thing to keep correct.
- **Server tasks instead of the batch job tables for replies.** Jobs would need a schema change and a
  second streaming path. A task keeps the existing lease, so maintenance and deployment already wait
  for it. The cost is that a restart loses a running reply, though never the message.
- **Constraints file instead of exact pins.** The package stays installable with newer releases while
  CI and the image stay reproducible.

## Refactoring

- `routes/turns.py` is the one place a Conversation message is validated and matched. Both Conversation
  routes use it. `sendConversationTurn` in `app.js` does the same for both composers.
- Removed functions that nothing in production called: three job creators that bypassed leases and
  snapshots, five generation wrappers that bypassed the size check, and four unused helpers. Their
  tests now cover the request builders that production uses, or create old-format jobs through
  `tests/legacy_jobs.py`.

## Data model

No schema change and no migration. New manual entries store an offset other than `+00:00` when the
writer is not on UTC. Every reader of `entry_date` already accepted that format.

**Upgrade note.** The request format version is now 4. Failed batch items from an earlier version refuse
a retry and must be generated again.

## Performance

Measured on one development machine with a fake model layer and 2,000 entries.

| Measure | Before | After |
|---|---|---|
| Slowest `/healthz` during apply-all | 5.45 s | 0.12 s |
| Timeline response | 163 to 198 ms | 150 to 199 ms |
| Apply-all preparation in total | About 5.5 s | About 5.5 s |

## Tests and checks

| Check | Command | Result |
|---|---|---|
| Baseline suite | `pytest -q -n 4` | Executed, failed: 10 failed, 981 passed |
| Final suite, clean Python 3.12, locked versions | `pytest -q`, test files split into three parallel runs | Executed, passed: 396 + 285 + 384 = 1,065 |
| New regression tests on the baseline code | `pytest tests/test_audit_regressions.py tests/test_routes_sse.py` | Executed: 27 failed, 11 passed, which confirmed the defects |
| Undefined and unused names | `ruff check src tests --select F` | Executed, passed |
| Deployment scripts | `shellcheck -S warning deploy/*.sh deploy/scripts/*.sh` | Executed, passed |
| Known vulnerabilities | `pip-audit -r constraints.txt --no-deps --disable-pip` | Executed, none found |
| Package outside the repository | Non-editable install in a clean environment, `uvicorn unflincher.app:app` from another directory | Executed, passed: pages and static files return 200 |
| Rendered pages | Playwright at 1440 and 390 px, 12 pages, with axe | Executed, passed: no axe violations, overflow, or policy errors |
| Failure journeys | Playwright: failed, empty, and retried replies, failed report, batch reload and item retry, draft, save | Executed, passed |
| Copilot runtime 1.0.79 with a stand-in model | Normal, dropped, cut-off, filtered, empty, and rejected answers, a stopped reader, and a killed process | Executed, passed: right outcome each time, and no prompt text left in the runtime's folder |
| Closed tabs | Playwright: tab closed or reloaded during a Conversation reply, a report, and an entry reply on a phone size, and a failure with nobody watching | Executed, passed, with axe on each state |
| Container image build | `podman build` | Not executed: no Podman here |
| Hosted CI | GitHub Actions on commit `992f717` | Executed, passed: 1,029 passed. Later commits are checked on the pull request. |
| Real Copilot model, Cloudflare Access, Safari | None | Blocked: no credentials, account, or browser here |

New test files: `tests/test_audit_regressions.py` (by finding ID), `tests/test_routes_generation.py`
(unattended generation), and `tests/test_static_conversation_js.py` (browser logic in Node). SDK
behavior is covered in `tests/test_llm_stream_completion.py`.

## Second review

A second pass over the complete diff found and fixed problems in this work itself:

- The time conversion produced invalid timestamps for Conversations, whose rows use a second stored
  format. A browser run exposed it, and both formats now have a test.
- The importer accepted dates such as `20260305`, which sort incorrectly.
- Comments still described removed functions.

It also found UX-10 and UX-11, which the first audit had missed.

## Before and after

Scores and their reasons are in the [scorecard](AUDIT_REPORT.md#quality-scorecard): overall 7 before
and 8 after. The largest gains are in UX, logic, performance, reliability, and build.

## Important files to review

`src/unflincher/llm.py`, `routes/generation.py`, `routes/turns.py`, `routes/chat.py`, `routes/new_entry.py`, `routes/sse.py`,
`importer.py`, `static/app.js`, `static/js/new-entry.js`, `constraints.txt`.

## Project status

| Question | Answer |
|---|---|
| Functionally complete | Yes for its stated scope. Entry editing, search, and export do not exist. |
| Buildable | The Python package, yes. The container image was not built. |
| Testable | Yes |
| Stable | Yes in every local test, with a simulated model |
| Maintainable | Yes |
| Ready for release | Not yet confirmed. First build the image, and generate one reflection, report, and Conversation with the real model. |

Unresolved issues, by priority and with reasons, are in the
[audit report](AUDIT_REPORT.md#unresolved-issues).
