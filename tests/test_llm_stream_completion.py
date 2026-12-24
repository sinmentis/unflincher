"""Unit tests for unflincher.llm.stream_completion against a FAKE Copilot SDK.

These never spawn the real Copilot CLI subprocess, touch the network, or need a real
COPILOT_GITHUB_TOKEN. We monkeypatch `unflincher.llm.CopilotClient` (the module-level SDK entry point)
with a fake that emits a scripted sequence of REAL session event-data objects, then assert
stream_completion translates them into the right yields, errors, and cleanup. Using the real
event-data classes keeps the type dispatch in the implementation honest — only the
client/session plumbing is faked."""
import asyncio
import types

import pytest

from copilot.generated.session_events import (
    AssistantIdleData,
    AssistantMessageData,
    AssistantMessageDeltaData,
    AssistantTurnRetryData,
    AssistantUsageData,
    SessionCompactionStartData,
    SessionErrorData,
    SessionIdleData,
)

import unflincher.llm as llm_module
from unflincher.llm import StreamRestarted, collect_text, stream_completion


@pytest.fixture(autouse=True)
def _reset_shared_client_state(monkeypatch):
    """Reset the shared-client lifecycle state before each test so tests in this file don't
    share state with each other or with tests in test_llm.py."""
    monkeypatch.setattr(llm_module, "_client", None)
    monkeypatch.setattr(llm_module, "_client_generation", 0)
    monkeypatch.setattr(llm_module, "_active_count", 0)
    monkeypatch.setattr(llm_module, "_refresh_active", False)
    monkeypatch.setattr(llm_module, "_lifecycle_cond", asyncio.Condition())
    yield


def _event(data):
    """Wrap event-data in the minimal shape stream_completion reads (`event.data`)."""
    return types.SimpleNamespace(data=data)


def _make_fake_copilot(events):
    """Build a fake CopilotClient class scripted to emit `events` (a list of event-data
    objects) after send(), plus a `record` dict capturing what the SUT did to the SDK."""
    record = {
        "create_kwargs": None,
        "started": False,
        "stopped": False,
        "sent": [],
        "deleted_session_ids": [],
    }

    class _FakeSession:
        def __init__(self, on_event):
            self._on_event = on_event

        async def send(self, prompt):
            record["sent"].append(prompt)
            for data in events:
                self._on_event(_event(data))
            return "fake-message-id"

    class _FakeClient:
        async def start(self):
            record["started"] = True

        async def create_session(self, **kwargs):
            record["create_kwargs"] = kwargs
            return _FakeSession(kwargs["on_event"])

        async def delete_session(self, session_id):
            record["deleted_session_ids"].append(session_id)

        async def stop(self):
            record["stopped"] = True

    return _FakeClient, record


async def _collect(system="人设", user="问题", model="test-model"):
    return [token async for token in stream_completion(system, user, model)]


async def test_streams_deltas_in_order_then_ends(monkeypatch):
    FakeClient, record = _make_fake_copilot([
        AssistantMessageDeltaData(delta_content="你", message_id="m1"),
        AssistantMessageDeltaData(delta_content="好", message_id="m1"),
        AssistantIdleData(),
    ])
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)

    tokens = await _collect(user="问题")

    # Deltas yielded in order, generator ends cleanly on idle.
    assert tokens == ["你", "好"]
    assert record["started"] is True
    assert record["stopped"] is False  # shared client not stopped per-call
    assert record["deleted_session_ids"] == [record["create_kwargs"]["session_id"]]
    assert record["sent"] == ["问题"]


async def test_empty_deltas_are_skipped(monkeypatch):
    FakeClient, _ = _make_fake_copilot([
        AssistantMessageDeltaData(delta_content="A", message_id="m1"),
        AssistantMessageDeltaData(delta_content="", message_id="m1"),
        AssistantMessageDeltaData(delta_content="B", message_id="m1"),
        AssistantIdleData(),
    ])
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    assert await _collect() == ["A", "B"]


async def test_model_passed_through_to_create_session(monkeypatch):
    FakeClient, record = _make_fake_copilot([
        AssistantMessageDeltaData(delta_content="ok", message_id="m1"), AssistantIdleData(),
    ])
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    await _collect(model="claude-sonnet-4.6")
    assert record["create_kwargs"]["model"] == "claude-sonnet-4.6"


async def test_system_message_replace_mode_passed(monkeypatch):
    # Locks in the anti-contamination behavior: diary's own persona text replaces the SDK's
    # default coding-agent system prompt.
    FakeClient, record = _make_fake_copilot([
        AssistantMessageDeltaData(delta_content="ok", message_id="m1"), AssistantIdleData(),
    ])
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    await _collect(system="扮演人生导师")
    assert record["create_kwargs"]["system_message"] == {
        "mode": "replace",
        "content": "扮演人生导师",
    }


async def test_available_tools_empty_disables_all_tools(monkeypatch):
    # Locks in the "no tool access" security property.
    FakeClient, record = _make_fake_copilot([
        AssistantMessageDeltaData(delta_content="ok", message_id="m1"), AssistantIdleData(),
    ])
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    await _collect()
    assert record["create_kwargs"]["available_tools"] == []


async def test_session_error_raises_model_session_error_with_message(monkeypatch):
    FakeClient, _ = _make_fake_copilot([
        SessionErrorData(error_type="model_error", message="rate limited"),
    ])
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    # ModelSessionError is a RuntimeError subclass, so callers using RuntimeError still work.
    with pytest.raises(RuntimeError, match="rate limited"):
        await _collect()
    with pytest.raises(llm_module.ModelSessionError, match="rate limited"):
        FakeClient2, _ = _make_fake_copilot([
            SessionErrorData(error_type="model_error", message="rate limited"),
        ])
        monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient2)
        monkeypatch.setattr(llm_module, "_client", None)
        await _collect()


async def test_client_not_stopped_when_session_error_raises_midstream(monkeypatch):
    FakeClient, record = _make_fake_copilot([
        AssistantMessageDeltaData(delta_content="partial", message_id="m1"),
        SessionErrorData(error_type="model_error", message="boom"),
    ])
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    with pytest.raises(RuntimeError, match="boom"):
        await _collect()
    # Shared client is NOT stopped for model-level errors (not a transport problem).
    assert record["stopped"] is False
    assert record["deleted_session_ids"] == [record["create_kwargs"]["session_id"]]


async def test_stall_timeout_raises_and_cleans_up(monkeypatch):
    # Simulate a wedged/crashed CLI subprocess: a delta arrives, then the stream goes silent
    # forever with NO idle/error event (the SDK's on_close just marks the client disconnected, it
    # does not synthesize a SessionErrorData). Without a stall timeout this would hang indefinitely.
    # The lone delta also proves the timer resets on progress: the SUT yields it, loops back, and
    # only then times out waiting for the next event.
    FakeClient, record = _make_fake_copilot([
        AssistantMessageDeltaData(delta_content="partial", message_id="m1"),
    ])
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    # Inject a tiny stall timeout so the suite doesn't wait the real 120s (matches this codebase's
    # monkeypatch-heavy test style; stream_completion reads the module constant at runtime).
    monkeypatch.setattr("unflincher.llm._STALL_TIMEOUT_SECONDS", 0.02)

    # Timeout-specific error, distinct from the "session error" message, and it arrives fast.
    with pytest.raises(llm_module.TransportStalledError, match="stall") as excinfo:
        await _collect()
    assert "session error" not in str(excinfo.value)
    # Partial token WAS yielded, so no retry and shared client is NOT torn down.
    assert record["stopped"] is False
    assert record["deleted_session_ids"] == [record["create_kwargs"]["session_id"]]


# What the runtime really does to a request, as observed with SDK 1.0.11 and runtime 1.0.79.

def _delta(text):
    return AssistantMessageDeltaData(delta_content=text, message_id="m1")


def _message(text):
    return AssistantMessageData(content=text, message_id="m1")


def _script(monkeypatch, *events):
    FakeClient, record = _make_fake_copilot(events)
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    return record


async def test_an_interrupted_answer_that_starts_over_is_not_spliced(monkeypatch):
    _script(
        monkeypatch, _delta("par"), AssistantTurnRetryData(turn_id="t"),
        _delta("whole "), _delta("answer"), _message("whole answer"), SessionIdleData(),
    )
    tokens = await _collect()
    assert tokens == ["par", StreamRestarted(""), "whole ", "answer"]

    async def replay():
        for token in tokens:
            yield token

    assert await collect_text(replay()) == "whole answer"


async def test_the_finished_message_is_authoritative(monkeypatch):
    _script(
        monkeypatch, _message("not streamed"), _delta("x"), _message("corrected"), SessionIdleData(),
    )
    assert await _collect() == ["not streamed", "x", StreamRestarted("not streamedcorrected")]


@pytest.mark.parametrize("ending", [
    [AssistantUsageData(model="m", finish_reason="length"), SessionIdleData()],
    [AssistantUsageData(model="m", finish_reason="content_filter"), SessionIdleData()],
    [AssistantUsageData(model="m", content_filter_triggered=True), SessionIdleData()],
    [SessionIdleData(aborted=True)],
    [SessionCompactionStartData()],
])
async def test_a_cut_off_answer_is_a_failure(monkeypatch, ending):
    record = _script(monkeypatch, _delta("looks fine"), *ending)
    with pytest.raises(llm_module.IncompleteCompletionError):
        await _collect()
    assert len(record["deleted_session_ids"]) == 1


async def test_a_normal_finish_reason_is_a_success(monkeypatch):
    _script(monkeypatch, _delta("ok"), AssistantUsageData(model="m", finish_reason="stop"), SessionIdleData())
    assert await _collect() == ["ok"]


async def test_a_session_error_keeps_its_type(monkeypatch):
    _script(monkeypatch, SessionErrorData(error_type="rate_limit", message="slow down", status_code=429))
    with pytest.raises(llm_module.ModelSessionError) as excinfo:
        await _collect()
    assert (excinfo.value.error_type, excinfo.value.status_code) == ("rate_limit", 429)


async def test_runtime_features_that_keep_or_rewrite_the_journal_are_off(monkeypatch):
    record = _script(monkeypatch, _delta("ok"), SessionIdleData())
    await _collect()
    sent = record["create_kwargs"]
    assert sent["enable_session_store"] is False
    assert sent["infinite_sessions"] == {"enabled": False}
    assert sent["memory"] == {"enabled": False}
    assert sent["enable_session_telemetry"] is False


async def test_isolation_options_exist_in_the_installed_sdk():
    import inspect

    from copilot import CopilotClient
    from unflincher.request_envelope import SESSION_ISOLATION

    accepted = inspect.signature(CopilotClient.create_session).parameters
    assert set(SESSION_ISOLATION) | {"session_id"} <= set(accepted)


async def test_a_reader_who_stops_early_leaves_no_session_behind(monkeypatch):
    record = _script(monkeypatch, _delta("a"), _delta("b"))
    stream = stream_completion("s", "u", "m")
    assert await anext(stream) == "a"
    await stream.aclose()
    assert record["deleted_session_ids"] == [record["create_kwargs"]["session_id"]]
    assert llm_module._active_count == 0


async def test_a_session_that_outlived_its_runtime_is_deleted_by_the_next_one(monkeypatch):
    FakeClient, record = _make_fake_copilot([_delta("ok"), SessionIdleData()])

    async def broken(self, session_id):
        raise BrokenPipeError

    working = FakeClient.delete_session
    FakeClient.delete_session = broken
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    monkeypatch.setattr(llm_module, "_undeleted_sessions", set())
    await _collect()
    left_behind = record["create_kwargs"]["session_id"]
    assert llm_module._undeleted_sessions == {left_behind}

    FakeClient.delete_session = working
    await llm_module._stop_shared_client(llm_module._client_generation)
    await llm_module._ensure_client()
    assert record["deleted_session_ids"] == [left_behind]
    assert llm_module._undeleted_sessions == set()


async def test_a_wedged_runtime_is_replaced_instead_of_waited_for(monkeypatch):
    clients = []

    class Wedged:
        def __init__(self):
            clients.append(self)
            self.killed = False

        async def start(self):
            pass

        async def create_session(self, **kwargs):
            await asyncio.Event().wait()

        async def force_stop(self):
            self.killed = True

        async def delete_session(self, session_id):
            await asyncio.Event().wait()

        async def stop(self):
            await asyncio.Event().wait()

        async def list_models(self):
            await asyncio.Event().wait()

    monkeypatch.setattr("unflincher.llm.CopilotClient", Wedged)
    monkeypatch.setattr(llm_module, "_undeleted_sessions", set())
    monkeypatch.setattr(llm_module, "_RUNTIME_REQUEST_TIMEOUT_SECONDS", 0.02)
    monkeypatch.setattr(llm_module, "_RUNTIME_CLEANUP_TIMEOUT_SECONDS", 0.02)
    with pytest.raises(llm_module.TransportStalledError):
        await asyncio.wait_for(_collect(), 5)
    with pytest.raises(llm_module.TransportStalledError):
        await asyncio.wait_for(llm_module.list_available_models(), 5)
    assert len(clients) == 3  # one replacement per call, each after killing the wedged process
    assert [c.killed for c in clients] == [True, True, False]
    assert (llm_module._active_count, llm_module._refresh_active) == (0, False)


async def test_a_dead_runtime_is_replaced_when_the_model_list_is_read(monkeypatch):
    alive = []

    class Client:
        def __init__(self):
            alive.append(self)

        async def start(self):
            pass

        async def stop(self):
            pass

        async def list_models(self):
            if self is alive[0]:
                raise BrokenPipeError
            off = types.SimpleNamespace(state="disabled")
            return [
                types.SimpleNamespace(id="auto", name="Auto"),
                types.SimpleNamespace(id="on", name="On", policy=None),
                types.SimpleNamespace(id="off", name="Off", policy=off),
            ]

    monkeypatch.setattr("unflincher.llm.CopilotClient", Client)
    # A model that the owner's Copilot policy turned off is not offered.
    assert await llm_module.list_available_models() == [("on", "On")]
    assert len(alive) == 2


async def test_cancelling_a_refresh_that_waits_does_not_lock_generation_out(monkeypatch):
    FakeClient, _ = _make_fake_copilot([])
    monkeypatch.setattr("unflincher.llm.CopilotClient", FakeClient)
    await llm_module._admit_generation()
    refresh = asyncio.create_task(llm_module.refresh_available_models())
    await asyncio.sleep(0.01)
    assert llm_module._refresh_active is True
    refresh.cancel()
    with pytest.raises(asyncio.CancelledError):
        await refresh
    await llm_module._release_generation()
    await asyncio.wait_for(llm_module._admit_generation(), 1)


def test_task_instructions_are_english_and_ask_for_the_owners_language():
    entry = {"id": 1, "title": "Lease", "entry_date": "2026-01-02 21:00:00", "content_text": "x"}
    report = llm_module.build_report_envelope([entry], "P", "m")
    chat = llm_module.build_entry_chat_envelope(entry, "R", [], "why", "P", "m")
    general = llm_module.build_general_chat_envelope([entry], [], "why", "P", "m")
    for envelope in (report, chat, general):
        assert (envelope.system_content + envelope.user_content).isascii()
        assert "not the language of these instructions" in envelope.system_content
    assert "2026-01-02" in chat.system_content
