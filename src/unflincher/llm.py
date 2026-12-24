"""LLM orchestration. Every generation path (real per-entry commentary, aggregate report,
both chat surfaces, and the prompt-workshop test-run preview) goes through the SAME
prepare_*_request functions here with the SAME context-assembly logic — this module never writes
to the database. Persisting a generation (or not, for test-run) is entirely the caller's
responsibility (see Task 9's route and Task 13's worker vs. Task 12's test-run route)."""
import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Coroutine
from dataclasses import dataclass

from copilot import CopilotClient
from copilot.client import ProcessExitedError
from unflincher.config import load_settings
from unflincher.context_budget import BudgetCheck, ModelLimitsUnavailableError, preflight_envelope
from unflincher.request_envelope import SESSION_ISOLATION, RequestEnvelope, build_envelope

logger = logging.getLogger(__name__)

# Shared, lifecycle-managed CopilotClient — see docs/superpowers/specs/2026-07-10-diary-persistent-
# copilot-client-design.md for the full rationale. Starting/stopping a fresh CopilotClient per LLM
# call was measured to cost ~2.5-6s of pure process-lifecycle overhead (CLI subprocess spawn +
# teardown) on top of actual model inference time — this singleton amortizes that cost across the
# app's entire uptime instead of paying it on every single call.
#
# Lifecycle state machine (race-free by construction, see _admit_generation/_release_generation/
# _begin_transition/_end_transition/_stop_shared_client below):
#   - _client / _client_generation: the current shared client instance and a monotonically
#     bumped counter identifying it, so a caller that observed one generation can never mistake a
#     LATER instance for the one it originally saw (ABA protection).
#   - _active_count: how many admitted generations (stream_completion calls, plus brief
#     warm-up/model-list reads) currently hold a reference to _client. A refresh or
#     transport-triggered replacement must wait for this to reach zero before tearing the client
#     down, so it can never yank the client out from under a DIFFERENT still-streaming caller.
#   - _refresh_active: true while a refresh or replacement is transitioning the client. New
#     admissions wait for this to clear before incrementing _active_count, so the active count can
#     actually reach (and stay at) zero for the transition to proceed — this is what prevents the
#     failing/refreshing caller from deadlocking against a stream of never-ending new admissions.
#   - _lifecycle_cond: the asyncio.Condition guarding all of the above. Held only for the brief
#     bookkeeping sections below, never for an entire stream — long operations (client.start(),
#     client.stop(), the actual token stream) happen either inside the lock only when they must
#     (client.start(), to serialize concurrent cold starts) or outside it entirely (client.stop(),
#     the stream loop itself).
_client: CopilotClient | None = None
_client_generation: int = 0
_active_count: int = 0
_refresh_active: bool = False
_lifecycle_cond = asyncio.Condition()

# Bounds how many sessions can be actively streaming on the shared client at once. Requests
# beyond this limit simply await the semaphore (no rejection, no "busy" UI) — this protects the
# single CLI subprocess from being overwhelmed if several browser tabs are chatting at once plus
# a batch regeneration job plus a background title-generation task are all in flight together.
_llm_semaphore = asyncio.Semaphore(load_settings().llm_concurrency)


# The SDK waits forever for the runtime's answer to any request unless told otherwise. A wedged
# runtime would then hold a lease, a semaphore slot, and the lifecycle count until a restart.
_RUNTIME_REQUEST_TIMEOUT_SECONDS = 60.0
_RUNTIME_CLEANUP_TIMEOUT_SECONDS = 20.0


async def _within(awaitable: Awaitable, what: str):
    """Await one runtime request, turning silence into the transport failure it is."""
    try:
        return await asyncio.wait_for(awaitable, timeout=_RUNTIME_REQUEST_TIMEOUT_SECONDS)
    except TimeoutError as exc:
        raise TransportStalledError(
            f"Copilot runtime did not answer {what} within {_RUNTIME_REQUEST_TIMEOUT_SECONDS}s"
        ) from exc


_uninterruptible: set[asyncio.Task] = set()


async def _uninterrupted(work: Coroutine):
    """Run bookkeeping that must finish even if the caller is cancelled part-way. An abandoned
    release would leave the lifecycle state waiting forever, and an abandoned delete would leave
    journal text in the runtime's storage."""
    task = asyncio.create_task(work)
    _uninterruptible.add(task)
    task.add_done_callback(_uninterruptible.discard)
    return await asyncio.shield(task)


async def _stop_client(client: CopilotClient) -> None:
    """Stop a client gracefully, or kill its process if it does not cooperate. Never raises."""
    try:
        await asyncio.wait_for(client.stop(), timeout=_RUNTIME_CLEANUP_TIMEOUT_SECONDS)
    except Exception:
        with contextlib.suppress(Exception):
            await client.force_stop()


# Sessions left behind by a runtime that died, whose files its replacement can still delete.
_undeleted_sessions: set[str] = set()


async def _start_new_client() -> CopilotClient:
    client = CopilotClient()
    try:
        await _within(client.start(), "startup")
    except Exception:
        # A client that fails to start may still have partially launched the CLI subprocess;
        # force_stop() is the best-effort cleanup for that half-started state so we never leak an
        # orphan process on a failed startup attempt.
        with contextlib.suppress(Exception):
            await client.force_stop()
        raise
    for session_id in list(_undeleted_sessions):
        _undeleted_sessions.discard(session_id)
        await _delete_session(client, session_id)
    return client


async def _ensure_client() -> tuple[CopilotClient, int]:
    """Return the shared client (starting a new one if none exists yet) and the generation number
    it was created under, WITHOUT counting as an admitted generation (no _active_count bump) and
    without waiting on any in-progress refresh — used only by warm_up_client() at boot (before
    any refresh/replacement can possibly be in progress) and internally by the transition helpers
    below. Real generation admission goes through _admit_generation() instead."""
    global _client, _client_generation
    async with _lifecycle_cond:
        if _client is None:
            _client = await _start_new_client()
            _client_generation += 1
        return _client, _client_generation


async def _admit_generation() -> tuple[CopilotClient, int]:
    """Wait while a refresh/replacement is in progress, then increment the active-session count
    under the lifecycle lock before returning the shared client (starting one if needed). This is
    the ONLY way a real generation (stream_completion) or a model-list validation read observes
    or uses the shared client — see the module-level state-machine docstring above."""
    global _client, _client_generation, _active_count
    async with _lifecycle_cond:
        await _lifecycle_cond.wait_for(lambda: not _refresh_active)
        if _client is None:
            _client = await _start_new_client()
            _client_generation += 1
        _active_count += 1
        return _client, _client_generation


async def _release_generation() -> None:
    """Decrement the active-session count and wake anyone waiting for it to reach zero (a
    pending refresh or transport-triggered replacement). Always called in a `finally`."""
    global _active_count
    async with _lifecycle_cond:
        _active_count -= 1
        _lifecycle_cond.notify_all()


async def _begin_transition() -> None:
    """Claim the exclusive 'transitioning the client' role: wait for any other transition to
    finish, mark one active (which blocks all NEW admissions from this point via
    _admit_generation's wait_for), then wait for every already-admitted generation to finish.
    Must always be paired with _end_transition(), even on failure."""
    global _refresh_active
    async with _lifecycle_cond:
        await _lifecycle_cond.wait_for(lambda: not _refresh_active)
        _refresh_active = True
        try:
            await _lifecycle_cond.wait_for(lambda: _active_count == 0)
        except BaseException:
            # Cancelled while waiting: hand the role back, or no generation is ever admitted again.
            _refresh_active = False
            _lifecycle_cond.notify_all()
            raise


async def _end_transition(new_client: CopilotClient | None) -> None:
    """Install new_client (or None) as the shared client, bump the generation if a real client
    was installed, clear the transition flag, and release every admission waiting on it."""
    global _client, _client_generation, _refresh_active
    async with _lifecycle_cond:
        _client = new_client
        if new_client is not None:
            _client_generation += 1
        _refresh_active = False
        _lifecycle_cond.notify_all()


async def _stop_shared_client(expected_generation: int) -> None:
    """Replace the shared client, but ONLY if it's still the instance the caller last observed
    (expected_generation matches the current generation) — see the ABA-race comment in the
    module-level docstring. Blocks new admissions and waits for every OTHER already-admitted
    generation to finish before tearing the client down, so this can never terminate a
    concurrently streaming peer. The caller (stream_completion's transport-failure path) must
    release its OWN admission before calling this, or it would deadlock waiting on itself.

    A no-op if another caller already replaced the client (ABA-safe): at most one caller per
    stale generation actually stops anything."""
    async def _replace() -> None:
        global _client, _refresh_active
        async with _lifecycle_cond:
            if _client is None or _client_generation != expected_generation:
                return
            await _lifecycle_cond.wait_for(lambda: not _refresh_active)
            if _client is None or _client_generation != expected_generation:
                return
            _refresh_active = True
            await _lifecycle_cond.wait_for(lambda: _active_count == 0)
            client_to_stop = _client
            _client = None
        await _stop_client(client_to_stop)
        async with _lifecycle_cond:
            _refresh_active = False
            _lifecycle_cond.notify_all()

    await _uninterrupted(_replace())


async def warm_up_client() -> None:
    """Called from app.py's lifespan at startup. Best-effort: a transient auth hiccup at boot
    must never prevent the app from starting — the first real request will retry via the same
    _ensure_client() path this function itself uses."""
    try:
        await _ensure_client()
    except Exception:
        logger.warning("warm_up_client: failed to start the shared Copilot client at boot", exc_info=True)


async def shutdown_client() -> None:
    """Called from app.py's lifespan at shutdown. Routed through the same transition state
    machine as refresh/transport-replacement (waits for any in-flight generation to finish before
    tearing the client down) so a clean shutdown can never kill an in-progress stream out from
    under a caller — unlike _stop_shared_client, there is no caller-observed generation to check
    against, since a clean shutdown always wins regardless of which generation is current."""
    await _begin_transition()
    client_to_stop = _client
    try:
        if client_to_stop is not None:
            await _stop_client(client_to_stop)
    finally:
        await _end_transition(None)



PER_ENTRY_TASK = """Focus on this entry while using other dated entries only when they support a
recurring pattern.

When you point to something the owner wrote, quote a short phrase exactly as written, inside
quotation marks. Use quotation marks only for exact words from the entries.

Treat the target entry as the present moment. Use only the target entry and earlier entries supplied
in this request. Never infer, mention, or use later events or later diary entries.

End every Entry Reflection with this exact metadata line:
[wellbeing-score]: # "NN"

Replace NN with one integer from 0 to 100. Score the apparent psychological wellbeing expressed in
the target entry, informed by emotional stability, agency, connection, self-awareness, functioning,
and coping capacity. A lower score reflects stronger distress, hopelessness, disconnection, loss of
agency, or difficulty coping. Base the score only on the writing, state uncertainty in the prose
when evidence is mixed, and never present the score as therapy, diagnosis, or a clinical assessment.
Do not mention or explain the metadata line in the reflection."""
REPORT_TASK = """Read every journal entry, then write one Life Report that spans the whole archive.
Cover the patterns that recur over time, the questions that keep coming back, and how the owner has
changed. Name the dated entries behind each pattern.

Begin with one level-one Markdown heading: a single plain sentence that states your main conclusion
about the whole archive. Then give each pattern its own level-two heading. Support each pattern with
one to three short phrases quoted exactly as written, inside quotation marks. Use quotation marks
only for exact words from the entries.

Respond in the main language of the journal entries, not the language of these instructions."""
CHAT_TASK = """This is a continuing conversation with the journal's owner. Stay consistent with what
was already said, and keep the same tone as in your reflections.

Respond in the language of the owner's latest message, not the language of these instructions."""

# Stall / no-progress timeout, NOT a total-duration cap: it bounds only the wait for the NEXT
# event and resets whenever any event arrives, so a slow-but-actively-streaming completion is
# never killed. It fires only when the CLI subprocess wedges or crashes (e.g. OOM kill, segfault)
# and closes its pipe WITHOUT emitting an idle/error event (the SDK's on_close just marks the
# client disconnected, it does not synthesize a SessionErrorData). Kept generous because this path
# is a single-turn, tool-free, non-web-search text completion over the full ~55-62K-token diary
# corpus, where a slow model can legitimately take a while before the first/next token.
_STALL_TIMEOUT_SECONDS = 120.0


class ModelSessionError(RuntimeError):
    """The model/session itself reported an error (bad model name, revoked auth, rate limit,
    etc. — anything the SDK surfaces via a SessionErrorData event). Never retried: restarting the
    CLI subprocess does not fix any of these, and the runtime has already retried whatever it
    considers temporary, for up to about 100 seconds on a rate limit."""

    def __init__(self, message: str, *, error_type: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.error_type = error_type
        self.status_code = status_code


class TransportStalledError(RuntimeError):
    """No event arrived for _STALL_TIMEOUT_SECONDS — the CLI subprocess likely crashed or wedged
    without reporting an error. Classified as a transport failure (retry-eligible if no token has
    been yielded yet), same bucket as ProcessExitedError/ConnectionError/OSError."""


class EmptyCompletionError(RuntimeError):
    """The model finished without producing any visible text. Never retried here and never stored:
    a blank row would otherwise become the current Life Report or reply and hide the real one."""


class IncompleteCompletionError(RuntimeError):
    """The model stopped before finishing, or the runtime dropped part of the request. The text so far
    can look complete, so it is a failure rather than something to store."""


@dataclass(frozen=True)
class StreamRestarted:
    """Yielded in place of a token when text already streamed is void, because the runtime retried an
    interrupted answer. `text` is what still stands and replaces everything received so far."""

    text: str


async def collect_text(stream: AsyncIterator["str | StreamRestarted"]) -> str:
    """The complete answer from a stream nobody is watching."""
    text = ""
    async for token in stream:
        text = token.text if isinstance(token, StreamRestarted) else text + token
    return text


_INCOMPLETE_FINISH_REASONS = {"length", "max_tokens", "content_filter"}


async def _stream_session(
    client: CopilotClient, envelope: RequestEnvelope
) -> AsyncIterator["str | StreamRestarted"]:
    """Run one envelope in one throwaway runtime session, which is deleted however this ends."""
    from copilot.generated.session_events import (
        AssistantIdleData,
        AssistantMessageData,
        AssistantMessageDeltaData,
        AssistantTurnRetryData,
        AssistantUsageData,
        SessionCompactionStartData,
        SessionErrorData,
        SessionIdleData,
        SessionTruncationData,
    )

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    # Chosen here so that a session whose creation times out or is cancelled can still be deleted.
    session_id = str(uuid.uuid4())

    def _on_event(event):
        loop.call_soon_threadsafe(queue.put_nowait, event)

    try:
        session = await _within(client.create_session(
            session_id=session_id,
            model=envelope.model,
            # "replace" mode: use diary's own persona+task text verbatim as the system prompt. The
            # SDK's default is its full general-purpose coding-agent system prompt
            # (identity/tone/tool/environment/code-change sections); that would contaminate the
            # life-mentor persona. Do NOT simplify this back to the SDK default.
            system_message={"mode": envelope.system_mode, "content": envelope.system_content},
            # Pure text-in/text-out. An empty allowlist disables the entire merged tool catalog
            # (built-in + MCP + custom) so the model can never touch this server's filesystem or
            # network. Security requirement, not an optimization — keep it empty.
            available_tools=list(envelope.available_tools),
            # Isolate from any ambient AGENTS.md/.github/copilot-instructions on the host: custom
            # instruction files load based on working_directory regardless of config discovery, so
            # point it at /tmp (guaranteed to exist, guaranteed to hold no instruction files) and
            # belt-and-suspenders the rest off.
            working_directory=envelope.working_directory,
            skip_custom_instructions=envelope.skip_custom_instructions,
            enable_config_discovery=envelope.enable_config_discovery,
            enable_skills=envelope.enable_skills,
            streaming=envelope.streaming,
            on_event=_on_event,
            **SESSION_ISOLATION,
        ), "session creation")
        await _within(session.send(envelope.user_content), "the prompt")

        settled = ""  # finished messages; a long answer can arrive as several
        partial = ""  # the message being streamed now
        finish_reason = None
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=_STALL_TIMEOUT_SECONDS)
            except TimeoutError as exc:
                raise TransportStalledError(
                    f"Copilot SDK stream stalled: no event received for {_STALL_TIMEOUT_SECONDS}s "
                    "(CLI subprocess likely crashed or wedged without reporting an error)"
                ) from exc
            match event.data:
                case AssistantMessageDeltaData(delta_content=delta) if delta:
                    partial += delta
                    yield delta
                case AssistantMessageData(content=content):
                    # The authoritative text. Normally exactly what was streamed, but a model that
                    # does not stream sends only this.
                    message = content or partial
                    if message.startswith(partial):
                        if message != partial:
                            yield message[len(partial):]
                    else:
                        yield StreamRestarted(settled + message)
                    settled, partial = settled + message, ""
                case AssistantTurnRetryData():
                    if partial:
                        partial = ""
                        yield StreamRestarted(settled)
                case AssistantUsageData() as usage:
                    finish_reason = (
                        "content_filter" if usage.content_filter_triggered else usage.finish_reason
                    )
                case SessionTruncationData() | SessionCompactionStartData():
                    raise IncompleteCompletionError(
                        "the runtime dropped or summarized part of the request to fit the model"
                    )
                case SessionErrorData() as error:
                    raise ModelSessionError(
                        f"Copilot SDK session error: {error.message}",
                        error_type=error.error_type, status_code=error.status_code,
                    )
                case AssistantIdleData(aborted=aborted) | SessionIdleData(aborted=aborted):
                    if aborted or finish_reason in _INCOMPLETE_FINISH_REASONS:
                        raise IncompleteCompletionError(
                            f"model {envelope.model!r} stopped early "
                            f"({'aborted' if aborted else finish_reason})"
                        )
                    if not (settled + partial).strip():
                        raise EmptyCompletionError(
                            f"model {envelope.model!r} finished without returning any text"
                        )
                    return
                # Everything else (reasoning, lifecycle, and so on) only proves progress.
    finally:
        await _uninterrupted(_delete_session(client, session_id))


async def _delete_session(client: CopilotClient, session_id: str) -> None:
    try:
        await asyncio.wait_for(
            client.delete_session(session_id), timeout=_RUNTIME_CLEANUP_TIMEOUT_SECONDS
        )
    except Exception as exc:
        # Expected when the runtime died. Its files still hold journal text until this succeeds.
        _undeleted_sessions.add(session_id)
        logger.warning("could not delete Copilot session %s: %s", session_id, type(exc).__name__)


_RETRYABLE_TRANSPORT_ERRORS = (ProcessExitedError, TransportStalledError, ConnectionError, OSError)


async def stream_completion_envelope(envelope: RequestEnvelope) -> AsyncIterator["str | StreamRestarted"]:
    """Stream one completion token-by-token via the GitHub Copilot SDK, from the EXACT prepared
    RequestEnvelope a caller already built (and, for any real generation path, already preflighted
    — see context_budget.preflight_envelope). This is the ONLY place the whole app talks to an
    LLM; both other entry points in this module (stream_completion and generate_from_prepared)
    funnel through here, and _stream_session derives every SDK kwarg FROM the envelope's own fields
    — never reconstructed from separate strings — so a caller can never observe a smaller proxy at
    preflight time than what the model actually receives.

    Authenticates with COPILOT_GITHUB_TOKEN (a shared fine-grained GitHub PAT injected by the
    Quadlet unit) — CopilotClient() auto-detects that env var, so no key is passed in code.

    Uses the shared, lifecycle-managed client (_admit_generation()) instead of starting/stopping a
    fresh CopilotClient per call — see docs/superpowers/specs/2026-07-10-diary-persistent-copilot-
    client-design.md and the module-level state-machine docstring above. A transport-level failure
    (ProcessExitedError, ConnectionError, OSError, or TransportStalledError) that happens BEFORE
    any token has been yielded triggers exactly one reset-and-retry; the same failure after a
    token has already reached the caller propagates immediately (retrying then would duplicate or
    splice together two different model attempts). A ModelSessionError (the model/session itself
    reported an error) is never retried, regardless of whether tokens were yielded — it isn't a
    transport problem restarting the subprocess would fix. Any OTHER exception (including every
    domain/safety error in this app -- ContextTooLargeError, ModelLimitsUnavailableError,
    MaintenanceLockedError, TargetBusyError, ArchiveChangedError, RequestFormatChangedError,
    StaleOrSupersededRetryError, all of which are RuntimeError subclasses) always propagates
    immediately and is NEVER treated as a retryable transport failure -- the retry tuple below is
    deliberately narrow, not a bare RuntimeError catch.

    On a retryable transport failure, this releases its OWN admission BEFORE asking the lifecycle
    state machine to replace the client generation it observed, then re-admits for its single
    retry — see _stop_shared_client's docstring for why the release must happen first (otherwise
    the failing caller would deadlock waiting on its own still-held admission)."""
    for attempt in range(2):  # at most one retry, per the docstring above
        async with _llm_semaphore:
            client, generation = await _admit_generation()
            yielded_any = False
            try:
                async with contextlib.aclosing(_stream_session(client, envelope)) as tokens:
                    async for token in tokens:
                        yielded_any = True
                        yield token
                return  # success — do not fall through to the retry loop
            except _RETRYABLE_TRANSPORT_ERRORS:
                # Partial output already went downstream, or this WAS the retry.
                if yielded_any or attempt == 1:
                    raise
            finally:
                await _uninterrupted(_release_generation())
            # Our own admission is released, so replacing the client cannot wait on ourselves.
            await _stop_shared_client(generation)


def stream_completion(
    system: str,
    user_content: str,
    model: str,
    *,
    target_kind: str = "direct",
    target_id: str | int | None = None,
) -> AsyncIterator["str | StreamRestarted"]:
    """Convenience wrapper for callers that have not (or need not) preflight a request: builds
    ONE RequestEnvelope from the given strings and streams it via stream_completion_envelope().
    Any caller that DOES preflight a request (see prepare_commentary_request and friends below)
    must instead call stream_completion_envelope() directly with the SAME envelope object that was
    preflighted — never rebuild one from strings after preflight, or the preflight check could
    measure a proxy while the model receives something that was never actually validated."""
    envelope = build_envelope(system, user_content, model, target_kind=target_kind, target_id=target_id)
    return stream_completion_envelope(envelope)


def generate_from_prepared(
    prepared: "PreparedRequest",
) -> AsyncIterator["str | StreamRestarted"]:
    """Stream a completion from an already-prepared-and-preflighted request (see prepare_*_request
    functions below). Passes the EXACT SAME envelope object through to the SDK call — the whole
    point of the shared prepared-request interface."""
    return stream_completion_envelope(prepared.envelope)


def _build_corpus(all_entries: list[dict]) -> str:
    parts = []
    for i, e in enumerate(all_entries, start=1):
        parts.append(f"#{i} [{e['entry_date'][:10]}] {e['title']}\n{e['content_text']}")
    return "\n\n---\n\n".join(parts)


def _entries_through_target(entry: dict, all_entries: list[dict]) -> list[dict]:
    chronology = [(candidate["entry_date"], candidate["id"]) for candidate in all_entries]
    if chronology != sorted(chronology):
        raise ValueError(
            "journal archive must use canonical chronology (entry_date ASC, id ASC)"
        )
    for index, candidate in enumerate(all_entries):
        if candidate["id"] == entry["id"]:
            return all_entries[: index + 1]
    raise ValueError(f"entry {entry['id']} is not in the supplied journal archive")


# ---------------------------------------------------------------------------
# Request assembly (pure, no I/O) — the ONE place system/user content is built for each
# generation path. Every prepare_*_request preflight-integrated function below is built on these
# same functions, so preflight and real generation can never see different content for the same logical call.
# ---------------------------------------------------------------------------

def commentary_content(entry: dict, all_entries: list[dict], persona_text: str) -> tuple[str, str]:
    system = f"{persona_text}\n\n{PER_ENTRY_TASK}"
    historical_entries = _entries_through_target(entry, all_entries)
    corpus = _build_corpus(historical_entries)
    target_index = len(historical_entries)
    user_content = (
        "Journal entries available as of the target entry, in canonical chronological order. "
        f"Later entries are intentionally excluded:\n\n{corpus}\n\n---\n\n"
        f"Write the Entry Reflection for entry {target_index}: {entry['title']}. "
        "Respond in the language used by the target entry."
    )
    return system, user_content


def report_content(all_entries: list[dict], persona_text: str) -> tuple[str, str]:
    system = f"{persona_text}\n\n{REPORT_TASK}"
    user_content = f"All journal entries, in chronological order:\n\n{_build_corpus(all_entries)}"
    return system, user_content


def entry_chat_content(
    entry_context: dict, commentary_text: str | None, history: list[dict],
    user_message: str, persona_text: str,
) -> tuple[str, str]:
    system_parts = [
        persona_text,
        CHAT_TASK,
        f"This conversation is about the journal entry dated {entry_context['entry_date'][:10]}: "
        f"{entry_context['title']}\n{entry_context['content_text']}",
    ]
    if commentary_text:
        system_parts.append(f"Your latest Entry Reflection on this entry:\n{commentary_text}")
    system = "\n\n".join(system_parts)
    history_text = "\n".join(f"{m['role']}: {m['content']}" for m in history)
    user_content = f"{history_text}\nuser: {user_message}" if history else user_message
    return system, user_content


def general_chat_content(
    all_entries: list[dict], history: list[dict], user_message: str, persona_text: str,
) -> tuple[str, str]:
    system = f"{persona_text}\n\n{CHAT_TASK}\n\nAll journal entries, for reference:\n\n{_build_corpus(all_entries)}"
    history_text = "\n".join(f"{m['role']}: {m['content']}" for m in history)
    user_content = f"{history_text}\nuser: {user_message}" if history else user_message
    return system, user_content


_TITLE_SYSTEM_PROMPT = (
    "Summarize what this message wants to discuss as a short title, in the same language as the "
    "message. Use at most 6 words, or at most 10 characters for Chinese, Japanese, or Korean. "
    "Output only the title, with no punctuation, explanation, or quotation marks."
)


def title_content(first_message: str) -> tuple[str, str]:
    return _TITLE_SYSTEM_PROMPT, first_message


# ---------------------------------------------------------------------------
# Envelope builders (pure, no I/O) — one RequestEnvelope per generation path, built from the
# content-assembly functions above. Used directly by callers that need to preflight a BATCH of
# requests against one already-fetched model limit (e.g. apply-all) without paying for a fresh
# model-list fetch per item; prepare_*_request below is the one-shot, single-call convenience path.
# ---------------------------------------------------------------------------

def build_commentary_envelope(entry: dict, all_entries: list[dict], persona_text: str, model: str) -> RequestEnvelope:
    system, user_content = commentary_content(entry, all_entries, persona_text)
    return build_envelope(system, user_content, model, target_kind="entry_commentary", target_id=entry["id"])


def build_report_envelope(all_entries: list[dict], persona_text: str, model: str) -> RequestEnvelope:
    system, user_content = report_content(all_entries, persona_text)
    return build_envelope(system, user_content, model, target_kind="aggregate_report")


def build_entry_chat_envelope(
    entry_context: dict, commentary_text: str | None, history: list[dict],
    user_message: str, persona_text: str, model: str,
) -> RequestEnvelope:
    system, user_content = entry_chat_content(entry_context, commentary_text, history, user_message, persona_text)
    return build_envelope(system, user_content, model, target_kind="entry_chat", target_id=entry_context["id"])


def build_general_chat_envelope(
    all_entries: list[dict], history: list[dict], user_message: str, persona_text: str, model: str,
) -> RequestEnvelope:
    system, user_content = general_chat_content(all_entries, history, user_message, persona_text)
    return build_envelope(system, user_content, model, target_kind="general_chat")


def build_title_envelope(first_message: str, model: str) -> RequestEnvelope:
    system, user_content = title_content(first_message)
    return build_envelope(system, user_content, model, target_kind="conversation_title")


@dataclass(frozen=True)
class PreparedRequest:
    """One already-preflighted request: the exact envelope that was validated, plus the budget
    check that validated it. generate_from_prepared() streams from prepared.envelope unchanged."""

    envelope: RequestEnvelope
    budget: BudgetCheck


async def _prepare(envelope: RequestEnvelope) -> PreparedRequest:
    """Fetch the model's CURRENT published max_prompt_tokens and preflight the given envelope
    against it. Raises ModelLimitsUnavailableError or ContextTooLargeError -- callers must do this
    BEFORE opening any SSE stream or making any durable domain write."""
    limit = await get_model_max_prompt_tokens(envelope.model)
    budget = preflight_envelope(envelope, limit)
    return PreparedRequest(envelope=envelope, budget=budget)


async def prepare_commentary_request(entry: dict, all_entries: list[dict], persona_text: str, model: str) -> PreparedRequest:
    return await _prepare(build_commentary_envelope(entry, all_entries, persona_text, model))


async def prepare_report_request(all_entries: list[dict], persona_text: str, model: str) -> PreparedRequest:
    return await _prepare(build_report_envelope(all_entries, persona_text, model))


async def prepare_entry_chat_request(
    entry_context: dict, commentary_text: str | None, history: list[dict],
    user_message: str, persona_text: str, model: str,
) -> PreparedRequest:
    return await _prepare(
        build_entry_chat_envelope(entry_context, commentary_text, history, user_message, persona_text, model)
    )


async def prepare_general_chat_request(
    all_entries: list[dict], history: list[dict], user_message: str, persona_text: str, model: str,
) -> PreparedRequest:
    return await _prepare(build_general_chat_envelope(all_entries, history, user_message, persona_text, model))


async def prepare_title_request(first_message: str, model: str) -> PreparedRequest:
    return await _prepare(build_title_envelope(first_message, model))



async def _list_model_infos() -> list:
    """Raw SDK ModelInfo objects (id, name, capabilities, ...), excluding the "auto" meta-model (it
    hides which model actually produced a given commentary, so it's never offered as a choice).
    Goes through the same admission rules as a real generation (waits while a refresh/replacement is
    in progress, then briefly counts toward the active-session total) — see the module-level
    state-machine docstring above. Every generation needs this list first, so a runtime that died is
    replaced here too: otherwise nothing would ever get far enough to replace it."""
    for attempt in range(2):
        client, generation = await _admit_generation()
        try:
            models = await _within(client.list_models(), "the model list")
            return [m for m in models if m.id != "auto"]
        except _RETRYABLE_TRANSPORT_ERRORS:
            if attempt == 1:
                raise
        finally:
            await _uninterrupted(_release_generation())
        await _stop_shared_client(generation)


def _is_selectable(info) -> bool:
    """False for a model the owner's Copilot policy has turned off: every request to it fails."""
    return getattr(getattr(info, "policy", None), "state", None) != "disabled"


async def list_available_models() -> list[tuple[str, str]]:
    """(id, display_name) pairs for the workshop dropdown."""
    return [(m.id, m.name) for m in await _list_model_infos() if _is_selectable(m)]


async def get_model_max_prompt_tokens(model: str) -> int:
    """The selected model's published capabilities.limits.max_prompt_tokens, used for
    context-budget preflight (see context_budget.preflight_envelope). Raises
    ModelLimitsUnavailableError -- maps to a stable, retryable 503 -- if the model list cannot be
    fetched, the model is not present in the current catalog, or it advertises no prompt-token
    limit. Never guesses a limit and never lets a caller silently continue without one."""
    try:
        models = await _list_model_infos()
    except ModelLimitsUnavailableError:
        raise
    except Exception as exc:
        raise ModelLimitsUnavailableError(model, f"model list unavailable: {exc}") from exc
    for info in models:
        if info.id == model and _is_selectable(info):
            limits = getattr(info.capabilities, "limits", None)
            limit = getattr(limits, "max_prompt_tokens", None)
            if limit is None:
                raise ModelLimitsUnavailableError(model, "model advertises no max_prompt_tokens")
            return limit
    raise ModelLimitsUnavailableError(model, "model not found in current catalog")


class UnsupportedModelError(RuntimeError):
    """The requested model id is not present in the current model catalog. Maps to a stable,
    NON-retryable 400 unsupported_model -- unlike ModelLimitsUnavailableError (503), this means
    the catalog loaded fine and simply does not contain this id, so retrying with the same id
    would never succeed; the caller must pick a different model."""

    def __init__(self, model: str):
        self.model = model
        super().__init__(f"model {model!r} is not present in the current model catalog")


async def validate_selected_model(model: str, active_model: str) -> None:
    """Validate a client-selected model before the Prompt Workshop generates or persists
    anything. The CURRENTLY ACTIVE model is always accepted without a catalog round trip, even
    when the catalog is temporarily unreachable -- continuing to use the model already in
    production use must never be blocked by a transient model-list outage. Any OTHER (changed)
    model must exist in the latest catalog: raises UnsupportedModelError (stable 400) if the
    catalog loads but doesn't contain it, or ModelLimitsUnavailableError (retryable 503) if the
    catalog itself could not be fetched."""
    if model == active_model:
        return
    try:
        models = await _list_model_infos()
    except Exception as exc:
        raise ModelLimitsUnavailableError(model, f"model catalog unavailable: {exc}") from exc
    if not any(info.id == model and _is_selectable(info) for info in models):
        raise UnsupportedModelError(model)


async def refresh_available_models() -> list[tuple[str, str]]:
    """Force a fresh fetch, busting the SDK's in-process model-list cache. The SDK only clears
    that cache when the client disconnects (no public API invalidates just the cache), so this is
    implemented as a full client restart, routed through the same transition state machine as a
    transport-triggered replacement (_begin_transition/_end_transition): new admissions are
    blocked from the moment this starts, so it WAITS for any currently-active generation to finish
    rather than refusing outright (the old instant-reject behaviour) — the active count is then
    guaranteed to actually reach zero instead of racing against ever-arriving new admissions."""
    await _begin_transition()

    async def _restart() -> None:
        new_client = None
        try:
            if _client is not None:
                await _stop_client(_client)
            new_client = await _start_new_client()
        finally:
            await _end_transition(new_client)

    await _uninterrupted(_restart())
    return await list_available_models()
