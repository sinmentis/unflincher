"""Stored generations outlive the request that started them (routes/generation.py): a closed tab never
loses a reply, a returning reader sees what is going on, and a failure says why."""
import asyncio
import json

import pytest
from starlette.requests import Request

import unflincher.llm as llm_module
from unflincher.routes.generation import failure_reason
from unflincher.routes.turns import MessageRequest


@pytest.fixture(autouse=True)
def _limits(monkeypatch):
    async def _limit(model):
        return 200_000

    monkeypatch.setattr(llm_module, "get_model_max_prompt_tokens", _limit)


@pytest.fixture
def entry_id(client):
    return client.app.state.db.execute(
        "INSERT INTO diary_entry (title, content_html_raw, content_html, content_text, entry_date, "
        "source) VALUES ('Lease', '<p>x</p>', '<p>x</p>', 'x', '2026-01-01', 'import')"
    ).lastrowid


@pytest.fixture
def session_id(client):
    return client.app.state.db.execute("INSERT INTO chat_session (title) VALUES ('t')").lastrowid


def _reply(monkeypatch, *tokens, error=None):
    async def _stream(envelope):
        for token in ["Title"] if envelope.target_kind == "conversation_title" else tokens:
            yield token
        if error and envelope.target_kind != "conversation_title":
            raise error

    monkeypatch.setattr(llm_module, "stream_completion_envelope", _stream)


def _scalar(client, sql, *args):
    return client.app.state.db.execute(sql, args).fetchone()[0]


def _events(text):
    frames = [f.split("\n", 1) for f in text.strip().split("\n\n")]
    return [(ev.removeprefix("event: "), data.removeprefix("data: ")) for ev, data in frames]


async def _leave_before_reading(response):
    """The browser is gone before the first byte is sent."""
    async def send(message):
        await asyncio.Event().wait()

    async def receive():
        return {"type": "http.disconnect"}

    await response({"type": "http", "method": "POST"}, receive, send)


def _request(client):
    return Request({"type": "http", "method": "POST", "path": "/x", "headers": [], "app": client.app})


async def _start(client, kind, entry_id, session_id):
    from unflincher.routes import chat, entry, report

    message = MessageRequest(message="why")
    request = _request(client)
    if kind == "report":
        return await report.trigger_report(request)
    if kind == "entry":
        return await entry.entry_chat(request, entry_id, message)
    if kind == "conversation":
        return await chat.send_session_message(request, session_id, message)
    return await chat.send_new_session_message(request, message)


@pytest.mark.parametrize("kind", ["report", "entry", "conversation", "new conversation"])
async def test_the_reply_is_stored_when_the_reader_leaves(
    client, entry_id, session_id, monkeypatch, kind
):
    _reply(monkeypatch, "whole ", "answer")
    response = await _start(client, kind, entry_id, session_id)
    tasks = list(client.app.state.generations._tasks)
    await _leave_before_reading(response)
    await asyncio.wait_for(asyncio.gather(*tasks), 5)

    query = (
        "SELECT body_text FROM aggregate_report" if kind == "report"
        else "SELECT content FROM chat_message WHERE role = 'assistant'"
    )
    assert _scalar(client, query) == "whole answer"
    assert _scalar(client, "SELECT COUNT(*) FROM generation_lease") == 0


async def test_shutdown_stops_running_generations_and_releases_them(
    client, entry_id, session_id, monkeypatch
):
    started = asyncio.Event()

    async def _stream(envelope):
        started.set()
        await asyncio.Event().wait()
        yield "never"

    monkeypatch.setattr(llm_module, "stream_completion_envelope", _stream)
    await _start(client, "new conversation", entry_id, session_id)
    await started.wait()
    await asyncio.wait_for(client.app.state.generations.shutdown(), 5)
    assert _scalar(client, "SELECT COUNT(*) FROM generation_lease") == 0
    assert _scalar(client, "SELECT COUNT(*) FROM chat_message WHERE role = 'assistant'") == 0


def test_a_restarted_answer_replaces_what_was_streamed(client, entry_id, monkeypatch):
    _reply(monkeypatch, "par", llm_module.StreamRestarted(""), "the ", "answer")
    text = client.post(f"/entry/{entry_id}/chat", json={"message": "why"}).text
    assert ("restart", '{"text": ""}') in _events(text)
    assert _scalar(client, "SELECT content FROM chat_message WHERE role='assistant'") == "the answer"


@pytest.mark.parametrize(("error", "reason"), [
    (llm_module.ModelSessionError("x", error_type="rate_limit"), "model_rate_limited"),
    (llm_module.ModelSessionError("x", error_type="quota"), "model_rate_limited"),
    (llm_module.ModelSessionError("x", status_code=429), "model_rate_limited"),
    (llm_module.ModelSessionError("x", error_type="authentication"), "model_auth_failed"),
    (llm_module.ModelSessionError("x", status_code=401), "model_auth_failed"),
    (llm_module.ModelSessionError("x", error_type="query"), "interrupted"),
    (llm_module.IncompleteCompletionError("x"), "reply_incomplete"),
    (llm_module.TransportStalledError("x"), "interrupted"),
])
def test_failure_reasons(error, reason):
    assert failure_reason(error) == reason


def test_a_failed_reply_explains_itself_now_and_later(client, entry_id, session_id, monkeypatch):
    _reply(monkeypatch, "par", error=llm_module.ModelSessionError("x", error_type="rate_limit"))
    question = 'Why "wait" <b>?'
    for url, page in [
        (f"/entry/{entry_id}/chat", f"/entry/{entry_id}"),
        (f"/chat/{session_id}/message", f"/chat/{session_id}"),
    ]:
        events = _events(client.post(url, json={"message": question}).text)
        assert events[-1] == ("error", json.dumps({"reason": "model_rate_limited"}))
        html = client.get(page).text
        assert "over its usage limit" in html.split("data-failed-notice", 1)[1][:200]
        # The unanswered turn is back in the composer, ready to be sent again.
        escaped = "Why &#34;wait&#34; &lt;b&gt;?"
        assert f'data-failed-turn="{escaped}"' in html
        assert f">{escaped}</textarea>" in html
    assert _scalar(client, "SELECT COUNT(*) FROM chat_message WHERE role='assistant'") == 0
    assert _scalar(client, "SELECT COUNT(*) FROM generation_lease") == 0


def test_an_answered_thread_shows_no_failure(client, session_id, monkeypatch):
    _reply(monkeypatch, "answer")
    client.post(f"/chat/{session_id}/message", json={"message": "why"})
    html = client.get(f"/chat/{session_id}").text
    assert "data-failed-notice" not in html
    assert "data-failed-turn" not in html
    assert "></textarea>" in html


def test_a_report_failure_is_shown_until_a_newer_report_exists(client, entry_id, monkeypatch):
    assert "data-failed-notice" not in client.get("/report").text
    _reply(monkeypatch, "par", error=llm_module.IncompleteCompletionError("length"))
    client.post("/report/generate")
    assert "stopped before finishing" in client.get("/report").text
    # A batch run may produce the next report without going through this route.
    client.app.state.db.execute(
        "INSERT INTO aggregate_report (prompt_version_id, model, body_text, covered_entry_count, "
        "status, created_at) VALUES ((SELECT MIN(id) FROM persona_prompt), 'm', 'b', 1, 'ok', "
        "datetime('now', '+1 minute'))"
    )
    assert "data-failed-notice" not in client.get("/report").text


def test_a_returning_reader_sees_a_running_generation(client, entry_id, session_id):
    from unflincher.db import acquire_lease, release_lease

    db = client.app.state.db
    db.execute(
        "INSERT INTO chat_message (thread_kind, session_id, role, content) "
        "VALUES ('general', ?, 'user', 'why')", (session_id,),
    )
    for target, kind, page in [
        ("report", "direct", "/report"),
        (f"entry-thread:{entry_id}", "thread", f"/entry/{entry_id}"),
        (f"conversation:{session_id}", "thread", f"/chat/{session_id}"),
    ]:
        url = f"/generation-status/{target}"
        lease = acquire_lease(db, target, "thread" if kind == "thread" else "direct", "t")
        html = client.get(page).text
        assert f'hx-get="{url}"' in html, page
        assert "data-failed-notice" not in html
        assert "data-failed-turn" not in html
        assert f'hx-get="{url}"' in client.get(url).text

        release_lease(db, lease)
        assert f'hx-get="{url}"' not in client.get(page).text
        idle = client.get(url)
        assert (idle.status_code, idle.headers["HX-Refresh"]) == (204, "true")


def test_the_title_falls_back_to_the_reply_model(client, monkeypatch):
    from unflincher.context_budget import ModelLimitsUnavailableError
    from unflincher.routes.chat import _TITLE_MODEL

    async def _limit(model):
        if model == _TITLE_MODEL:
            raise ModelLimitsUnavailableError(model, "not in this plan")
        return 200_000

    monkeypatch.setattr(llm_module, "get_model_max_prompt_tokens", _limit)
    _reply(monkeypatch, "answer")
    client.post("/chat/message", json={"message": "why"})
    assert _scalar(client, "SELECT title FROM chat_session").endswith("· Title")
