# Repository audit

Baseline: commit `bec8097`, audited 2026-12-24. Status columns are updated as fixes land. The
companion [implementation report](IMPLEMENTATION_REPORT.md) describes what changed and how it was
verified.

## Executive summary

Unflincher is a small, unusually careful codebase. The generation-safety core (exclusive leases,
archive snapshots, request fingerprints, crash recovery, maintenance gate) is coherent and well
tested, model output is sanitized, and the rendered interface has a consistent visual system with no
automated WCAG violations on any private page.

The weaknesses are at the edges of that core, where ordinary use happens:

- **Chronology, the product's central promise, was wrong for owners far from UTC.** Two entries
  written on one local day could be stored in reverse order, so a reflection could see later writing.
- **Failure paths lost trust.** A model that returned nothing was stored as a successful blank Life
  Report. Retrying a failed message duplicated it, or created a second Conversation.
- **Main was red.** Unpinned dependencies let `sse-starlette` 4 break ten tests, and CI has failed
  since 2026-12-07 with no application change.
- **The documented Cloudflare Access bootstrap could never work**, because the script sent a literal
  row of asterisks instead of its token.
- **The Copilot runtime worked against the product's promises.** Its defaults kept journal text on disk
  after deletion and could summarize a long archive. Interrupted or cut-off answers were stored as
  complete.
- **Regenerating a large archive froze the whole server** for seconds, health check included.

## Repository understanding

**Stack.** Python 3.12+, FastAPI, Jinja2, htmx, Server-Sent Events, SQLite in WAL mode, plain
JavaScript and CSS with no build step, GitHub Copilot SDK. Deployed as one Podman container behind
Cloudflare Access. The public site in `site/` is static and independent.

| Subsystem | Files | Role |
|---|---|---|
| Persistence and safety | `db.py` | Schema, migrations, leases, snapshots, recovery, maintenance gate |
| Model access | `llm.py`, `request_envelope.py`, `context_budget.py` | One shared client, one request shape, one size check |
| Background work | `regen_enqueue.py`, `worker.py` | Preflight, atomic enqueue, bounded execution, retry |
| Web | `routes/`, `templates/`, `static/` | Six pages, SSE streaming, htmx polling |
| Boundary | `auth.py`, `csrf.py`, `sanitize.py`, `routes/dash_control.py` | Access JWT, CSRF, output sanitizing, control token |
| Operations | `cli.py`, `probe.py`, `deploy/` | Import, bootstrap, backup, restore drill, deploy |

**Critical paths.** (1) Write: browser to `POST /new` to `diary_entry`. (2) Reflect: preflight, atomic
job plus lease plus snapshot, worker, `entry_commentary`. (3) Report and Conversation: lease,
preflight, SSE stream, persist, release. (4) Startup: schema check, stale lease removal, job recovery.

**Sources of truth.** `diary_entry` ordered by `(entry_date, id)` is the archive. The highest `ok`
result ID is the current reflection or report. The single active `persona_prompt` row holds both the
instructions and the model.

## Findings

Confidence is **C** (confirmed by reproduction or a direct run) or **S** (strongly evidenced from the
implementation). IDs match the regression tests in `tests/test_audit_regressions.py`.

### Data and logic

| ID | Sev | Conf | Finding, evidence, and root cause | Impact | Remedy | Status |
|---|---|---|---|---|---|---|
| DATA-1 | P1 | C | `routes/new_entry.py` joined the owner's local date to the server's UTC time of day. In Auckland, 09:00 and 21:00 on one day were stored as 20:00 and 08:00. | Same-day entries sort in reverse. The later one leaks into the earlier one's reflection, which the product promises never happens. | Browser sends its timestamp with offset | Fixed |
| DATA-2 | P2 | C | `POST /new` accepted blank content, and entries cannot be deleted. | Permanent empty archive rows | Reject on client and server | Fixed |
| DATA-3 | P2 | C | Report history sorted by second-resolution `created_at`, while "current" uses the highest ID. | Version numbers can run backwards and disagree with the current report | Sort by ID | Fixed |
| DATA-4 | P1 | C | `import_excel` inserted every row unconditionally. | A second run doubles the archive with no way to undo it | Skip rows already imported | Fixed |
| DATA-5 | P1 | C | A missing date cell became the text `None`. | Wrong chronology, and `/new` then fails for good on date parsing | Validate, name the row, import nothing | Fixed |
| FUNC-1 | P2 | C | Chat and rename routes read `body["message"]` unchecked. | Missing field returns 500, blank text is stored and sent | Typed request bodies | Fixed |
| FUNC-2 | P2 | C | Life Report and apply-all ran on an empty archive. | A paid model call that can only invent content | Refuse, and disable the buttons | Fixed |
| FUNC-3 | P2 | S | The title prompt asked for "at most 10 Chinese characters" in all cases. | English owners get Chinese Conversation titles | Language-neutral prompt | Fixed |

### Reliability and performance

| ID | Sev | Conf | Finding, evidence, and root cause | Impact | Remedy | Status |
|---|---|---|---|---|---|---|
| REL-1 | P1 | C | `stream_completion_envelope` treated idle with no text as success. | A blank report or reply is stored and becomes current, hiding the previous one | Raise a named error | Fixed |
| REL-2 | P1 | C | The user turn is stored before the reply. After a failure, resending stored it again. | Duplicated turns pollute every later prompt | Reuse an identical unanswered turn | Fixed |
| REL-3 | P1 | C | The browser learned a new Conversation's ID only from the final event. | Retrying a failed first message creates another Conversation | Announce the ID first | Fixed |
| REL-4 | P2 | C | The finished reply waited for the title model, up to two 120 second stalls. | Completed answers look stuck | Short grace period | Fixed |
| REL-5 | P2 | C | If the first network send failed, neither cleanup path ran. | The lease stays held, so that thread is busy until restart | Clean up around the whole response | Fixed |
| PERF-1 | P1 | C | Apply-all builds and hashes one growing request per entry without yielding. 2,000 entries blocked `/healthz` for 5.45 s. | Every tab and stream freezes | Yield between requests | Fixed |
| PERF-2 | P3 | C | The timeline ran one joined query per entry and loaded each reflection's full text. 163 to 198 ms at 2,000 entries. | Slower as the archive grows | One set query | Partly fixed: 150 to 199 ms, now mostly rendering 2,000 rows |

### Security

| ID | Sev | Conf | Finding, evidence, and root cause | Impact | Remedy | Status |
|---|---|---|---|---|---|---|
| SEC-1 | P2 | C | No Content-Security-Policy, framing, sniffing, or referrer headers. | No second layer behind the sanitizer for a private journal | Add headers, no inline script | Fixed |
| SEC-2 | P2 | C | The Access signing-key fetch is blocking and ran on the event loop. | One slow Cloudflare response stalls the app | Run it in a thread | Fixed |

No P0 was found. `pip-audit` reported no known vulnerabilities. SQL is parameterized, imported and
generated HTML pass an allowlist, tools are disabled for the model, and the control token is compared
in constant time. This was a code review with targeted tests, not a penetration test.

### Experience and accessibility

| ID | Sev | Conf | Finding, evidence, and root cause | Impact | Remedy | Status |
|---|---|---|---|---|---|---|
| UX-1 | P2 | C | Entries with no title render as an empty timeline link and an empty page heading. | Unrecognizable, and unnamed for screen readers | Label with the opening words | Fixed |
| UX-2 | P2 | C | The recency note compared local dates with UTC. | "Last entry -1 days ago" | Anchor on the latest entry | Fixed |
| UX-3 | P2 | C | The language cookie had no lifetime. | Language resets when the browser closes | One year | Fixed |
| UX-4 | P2 | C | A sent message stayed in the composer and never appeared in the thread until the full reply arrived. | No sign that the message was accepted | Show it at once, restore on failure | Fixed |
| UX-5 | P2 | C | Message, session, and report times were raw UTC. | Wrong clock for almost every owner | Localize in the browser | Fixed |
| UX-6 | P2 | S | Enter during Safari IME composition reports key code 229 with `isComposing` false. | Half-typed Chinese, Japanese, or Korean is sent | Check both signals | Fixed |
| UX-7 | P3 | C | The last 500 ms of typing was lost when leaving the Write page. | Lost words | Flush on page hide | Fixed |
| UX-8 | P3 | C | Preview options in Prompt Workshop show only titles, which repeat. | Cannot tell entries apart | Prefix the date | Fixed |
| UX-9 | P3 | C | Busy and maintenance refusals in a stream read as "interrupted". | Misleading advice | Specific messages | Fixed |
| UX-10 | P2 | C | Prompt Workshop showed batch progress only to the tab that started it. | Reloading hid a running batch and every retry button for its failures | Render the latest unfinished batch with the page | Fixed |
| UX-11 | P3 | C | The Write form was unlocked again as soon as the save returned, before the browser left the page. | A second click stored the entry twice, and entries cannot be deleted | Keep it locked after a successful save | Fixed |

### Copilot SDK

A dedicated review of how the application uses GitHub Copilot SDK 1.0.11 with runtime 1.0.79. C here
means reproduced with the real runtime against a local stand-in for the model, or with a direct run of
the SDK. No request reached a real Copilot model.

| ID | Sev | Conf | Finding, evidence, and root cause | Impact | Remedy | Status |
|---|---|---|---|---|---|---|
| SDK-1 | P1 | C | The runtime's cross-session store is on by default. After the session was deleted and the client stopped, `~/.copilot/session-store.db` still held the prompt. | Journal text accumulates outside the application's database, unknown to the owner | Turn the store and related features off | Fixed |
| SDK-2 | P1 | C | When the model connection drops mid-answer, the runtime retries and streams from the start. The application appended the second attempt to the first. | A spliced answer is stored as the report or reply | Follow the runtime's retry event and replace the void text | Fixed |
| SDK-3 | P1 | C | Answers that ended with `length` or `content_filter`, or were aborted, ended like complete ones. | A cut-off answer is stored and becomes current | Treat them as failures | Fixed |
| SDK-4 | P1 | S | Automatic compaction is on by default and summarizes a session at 80% of the context window. | Breaks the promise never to summarize the archive | Turn it off, and fail if it is ever reported | Fixed |
| SDK-5 | P1 | C | If the runtime process died, reading the model list failed, and every generation reads it first. Nothing replaced the process. | All generation returns 503 until a restart | Replace the runtime and retry once | Fixed |
| SDK-6 | P2 | S | Session creation, sending, the model list, and cleanup had no timeout. | One silent runtime call holds its lease and slot forever | Bound each call, then kill the process | Fixed |
| SDK-7 | P2 | S | Cancellation while the client was being replaced could leave the replacement flag set. | No generation is admitted again | Finish this bookkeeping even when cancelled | Fixed |
| SDK-8 | P2 | C | A session whose runtime died was never deleted, so its files stayed. | Journal text left on disk | The next runtime deletes it | Fixed |
| SDK-9 | P2 | S | The title model is fixed and had no alternative. Models that the owner's policy disables were offered. | Date-only titles, and choices that always fail | Fall back to the selected model, hide disabled ones | Fixed |
| SDK-10 | P2 | C | Usage limits and rejected sign-ins read as "Generation interrupted". | The owner cannot tell what to do | Specific messages in nine languages | Fixed |
| SDK-11 | P2 | S | The Life Report and Conversation instructions were in Chinese, and the entry Conversation did not state the entry's date. | Replies can drift to Chinese, and dates cannot be cited | English instructions that ask for the owner's language, with the date | Fixed |
| REL-6 | P2 | C | Generation stopped when its request ended. | Closing the tab or locking a phone loses a paid reply | Run it on the server, show its state on return | Fixed |
| UX-12 | P2 | C | A Conversation opened at its first message, and a new Life Report streamed below the current one. | The newest reply, status, or failure is out of view | Open at the latest question, stream above the report | Fixed |
| UX-13 | P3 | C | A long Conversation could not be scrolled with the keyboard. | Keyboard-only readers cannot reach earlier turns | Make the thread focusable | Fixed |

### Build, deployment, tests, and documentation

| ID | Sev | Conf | Finding, evidence, and root cause | Impact | Remedy | Status |
|---|---|---|---|---|---|---|
| OPS-1 | P1 | C | `deploy/create-access-unflincher-app.sh` sent `Authorization: ******`, a redaction that was committed. | The documented login gate cannot be created | Send the loaded token | Fixed |
| OPS-2 | P1 | C | Open-ended dependency ranges, no lock. `sse-starlette` 4 reads a request field that the test scopes omitted. | CI red since 2026-12-07, and any image rebuild can change behavior | Locked versions for CI and image, and valid test scopes | Fixed |
| OPS-3 | P2 | C | The built wheel held none of the templates or static files, and paths were relative to the working directory. | The installed package only runs from a checkout | Package the files, resolve from the module | Fixed |
| ARCH-1 | P3 | C | Functions that no production code calls, including job creators that skip leases and snapshots. | Unsafe seams that look supported | Remove | Fixed |
| DOC-1 | P2 | C | The README promised that every prior Entry Reflection is kept. The code deletes them. | Users can lose text they expect to keep | Correct the README | Fixed |
| DOC-2 | P2 | C | `UNFLINCHER_LLM_MODEL` was described as the Perspective's default model. Only the deploy probe reads it. | A setting that silently does nothing | Correct the reference | Fixed |

## Quality scorecard

| Dimension | Before | After | Basis for the baseline score | Basis for the final score |
|---|---|---|---|---|
| Product coherence | 8 | 8 | Clear purpose and boundaries. No way to correct an entry. | Unchanged. Still no way to correct an entry. |
| UI quality | 8 | 8 | One consistent system at both sizes. Blank rows for untitled entries. | Unchanged system. Untitled entries and the empty report page now read correctly. |
| UX quality | 6 | 8 | Good structure, weak feedback while sending and after failure | Sending, failing, and retrying now give clear feedback. A started reply survives a closed tab. |
| Functional completeness | 7 | 8 | All six areas work. Edge inputs did not. | Edge inputs are handled. Entry editing, search, and export are absent. |
| Logic correctness | 6 | 8 | Strong core, but DATA-1 broke the main invariant | Same-day order holds for new entries. Old rows cannot be repaired safely. |
| Architecture | 8 | 8 | Clear seams, one request path. `db.py` is large. | Unsafe seams removed. `db.py` is still about 2,200 lines. |
| Code quality | 7 | 8 | Careful and explicit. Dead code and very long comments. | Dead code removed, bodies typed. Long comments remain. |
| Data architecture | 7 | 8 | Sound schema and snapshots. Import was not repeatable. | Import is repeatable and validated |
| State management | 7 | 8 | Server-owned, but failed turns left duplicated state | A failed turn is continued, not copied |
| Performance | 6 | 8 | Fast pages, one severe event-loop stall | Worst health check during apply-all fell from 5.45 s to 0.12 s. Its preparation is still quadratic. |
| Reliability | 5 | 8 | Excellent job recovery, but empty, cut-off, and spliced replies were stored, and a dead runtime needed a restart | These replies are failures now, and a dead runtime is replaced |
| Security | 6 | 8 | Good boundary, but the runtime kept journal text, and no browser-side second layer | The runtime keeps nothing after a request. Browser-side policy added. No external test was performed. |
| Test quality | 8 | 8 | 991 tests with real behavior. Several pin markup text. | Added failure-path and browser-logic tests. Many older tests still pin markup. |
| Build and release quality | 5 | 7 | Rigorous deploy script on top of unlocked inputs and red CI | Locked, and green locally and in hosted CI. The image was not built. |
| Accessibility | 8 | 8 | No axe violations on private pages. Unnamed links for untitled entries. | No axe violations on the final pages, including running and failed states. No screen reader session was run. |
| Documentation | 7 | 8 | Extensive, with two false statements | False statements corrected |
| **Overall** | **7** | **8** | | |

## Prioritized improvement plan

| Order | Work | Impact | Risk | Complexity | Depends on | Verified by |
|---|---|---|---|---|---|---|
| 1 | OPS-2 test scopes, OPS-1 | High | Low | Low | None | Full suite, script test |
| 2 | DATA-1, DATA-4, DATA-5, REL-1 | High | Low | Medium | None | Regression tests |
| 3 | REL-2, REL-3, REL-4, REL-5, UX-4 | High | Medium | Medium | Item 2 | Tests and a browser run with failures |
| 4 | PERF-1, SEC-2, PERF-2 | High | Low | Low | None | Timed health checks |
| 5 | FUNC-1 to FUNC-3, DATA-2, DATA-3 | Medium | Low | Low | None | Regression tests |
| 6 | SEC-1 | Medium | Medium | Low | None | Browser console on every page |
| 7 | UX-1 to UX-11 | Medium | Low | Medium | None | Screenshots and axe |
| 8 | OPS-2 lock, OPS-3 | High | Medium | Medium | Item 1 | Clean install and wheel run |
| 9 | ARCH-1, DOC-1, DOC-2 | Low | Low | Low | All above | Full suite |
| 10 | SDK-1 to SDK-11, REL-6, UX-12, UX-13 | High | Medium | High | Items 2 and 3 | Real runtime with a stand-in model, tests, and a browser run with closed tabs |

## Unresolved issues

| Priority | Issue | Why it was left |
|---|---|---|
| P2 | Entries cannot be edited, deleted, searched, or exported in the app | A product decision. Editing an entry also affects the reflections and snapshots built on it. |
| P2 | Entries already stored on one day with a UTC time of day may be in the wrong order | The original local time was never recorded, so a repair would be a guess about private data |
| P2 | The English task instructions and the new failure handling have not been compared on a real Copilot model | No credentials here, and the owner asked to skip this test |
| P3 | A Life Report or Conversation reply that is running when the server restarts is lost. The message stays and can be sent again. | Restart recovery exists only for batch jobs. The deploy script already waits for running work. |
| P3 | The runtime puts the current date and time before every prompt | It cannot be turned off, and it reveals nothing private |
| P3 | Preparing a very large batch is quadratic in archive size. It no longer blocks other requests. | An incremental prefix hash would change the stored fingerprint contract |
| P3 | The recency note and a new Conversation's date title use the UTC day, so either can be one day off | Cosmetic. The server does not know the owner's time zone. |
| P3 | The CSRF cookie has no `Secure` attribute | Setting it breaks plain HTTP local use. Access and HTTPS protect the deployed app. |
| P3 | The public demo has nested page landmarks | Best practice only, and its markup is tied to recorded image provenance |
| P4 | `db.py` holds schema, migrations, leases, and queries in one file | Splitting it changes no behavior and would hide this review's diff |
