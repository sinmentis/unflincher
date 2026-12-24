# Implementation report

This describes the changes made for the findings in the [audit report](AUDIT_REPORT.md), against
baseline commit `bec8097`. Finding IDs in parentheses lead to the evidence.

## Outcome

33 of 34 findings are fixed. PERF-2 is only partly improved. The full suite went from 10 failed and
981 passed to 1,029 passed. No route, database schema, or stored value was changed, so an existing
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

### Interface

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
| Final suite, clean Python 3.12, locked versions | `pytest -q`, test files split into three parallel runs | Executed, passed: 274 + 460 + 295 = 1,029 |
| New regression tests on the baseline code | `pytest tests/test_audit_regressions.py tests/test_routes_sse.py` | Executed: 27 failed, 11 passed, which confirmed the defects |
| Undefined and unused names | `ruff check src tests --select F` | Executed, passed |
| Deployment scripts | `shellcheck -S warning deploy/*.sh deploy/scripts/*.sh` | Executed, passed |
| Known vulnerabilities | `pip-audit -r constraints.txt --no-deps --disable-pip` | Executed, none found |
| Package outside the repository | Non-editable install in a clean environment, `uvicorn unflincher.app:app` from another directory | Executed, passed: pages and static files return 200 |
| Rendered pages | Playwright at 1440 and 390 px, 12 pages, with axe | Executed, passed: no axe violations, overflow, or policy errors |
| Failure journeys | Playwright: failed, empty, and retried replies, failed report, batch reload and item retry, draft, save | Executed, passed |
| Container image build | `podman build` | Not executed: no Podman here |
| Hosted CI | GitHub Actions on commit `992f717` | Executed, passed: 1,029 passed |
| Real Copilot model, Cloudflare Access, Safari | None | Blocked: no credentials, account, or browser here |

New test files: `tests/test_audit_regressions.py` (by finding ID) and
`tests/test_static_conversation_js.py` (browser logic in Node).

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

`src/unflincher/routes/turns.py`, `routes/chat.py`, `routes/new_entry.py`, `routes/sse.py`,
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
