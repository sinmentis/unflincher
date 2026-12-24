"""Regression tests for defects found and fixed in the repository audit (docs/AUDIT_REPORT.md).

Each test names the finding ID it guards so a future failure leads straight to the evidence."""
import json
import types

import openpyxl
import pytest

import unflincher.llm as llm_module
from unflincher.db import get_connection, init_schema
from unflincher.importer import ImportFormatError, import_excel
from unflincher.routes.sse import sse_response

IMPORT_HEADER = ["标题", "链接", "创建时间", "修改时间", "内容"]


@pytest.fixture
def limits(monkeypatch):
    async def _limit(model):
        return 200_000

    monkeypatch.setattr(llm_module, "get_model_max_prompt_tokens", _limit)


def _fail_replies(monkeypatch):
    async def _stream(envelope):
        if envelope.target_kind == "conversation_title":
            return
        yield "partial"
        raise llm_module.ModelSessionError("rate limited")

    monkeypatch.setattr(llm_module, "stream_completion_envelope", _stream)


def _succeed_replies(monkeypatch, seen=None):
    async def _stream(envelope):
        if seen is not None:
            seen.append(envelope)
        yield "answer"

    monkeypatch.setattr(llm_module, "stream_completion_envelope", _stream)


def _write_entry(client, **fields):
    payload = {"title": "t", "content": "c", **fields}
    response = client.post("/new", json=payload)
    assert response.status_code == 200, response.text
    return response.json()["entry_id"]


def _post_ignoring_stream_error(client, url, payload):
    """The test client re-raises the mid-stream failure a browser sees as a cut connection."""
    try:
        return client.post(url, json=payload).text
    except llm_module.ModelSessionError:
        return ""


# DATA-1: same-day order follows the owner's clock, not UTC time-of-day glued to a local date.
def test_same_day_entries_keep_local_writing_order(client, monkeypatch):
    # 09:00 and 21:00 in Auckland are 20:00 and 08:00 UTC, so UTC time-of-day reverses them.
    import datetime as dt

    import unflincher.routes.new_entry as module

    def write(local, utc_hour):
        class _Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 3, 5, utc_hour, tzinfo=dt.timezone.utc)

        monkeypatch.setattr(module, "datetime", _Clock)
        return _write_entry(client, entry_date="2026-03-05", written_at=local)

    morning = write("2026-03-05T09:00:00+13:00", 20)
    evening = write("2026-03-05T21:00:00+13:00", 8)
    db = client.app.state.db
    ordered = [r["id"] for r in db.execute("SELECT id FROM diary_entry ORDER BY entry_date, id")]
    assert ordered == [morning, evening]
    row = db.execute("SELECT entry_date FROM diary_entry WHERE id = ?", (morning,)).fetchone()
    assert row["entry_date"] == "2026-03-05T09:00:00+13:00"


@pytest.mark.parametrize("bad", ["yesterday", "2026-03-05T09:00:00"])
def test_written_at_must_be_a_timestamp_with_an_offset(client, bad):
    response = client.post("/new", json={"title": "t", "content": "c", "written_at": bad})
    assert response.status_code == 400


# DATA-2: an archive row that is blank or malformed can never be stored.
def test_blank_entry_is_rejected(client):
    response = client.post("/new", json={"title": "t", "content": "  \n "})
    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "empty_content"
    assert client.app.state.db.execute("SELECT COUNT(*) FROM diary_entry").fetchone()[0] == 0


# FUNC-1: a missing or blank message is a client error, not a 500 or an empty turn.
@pytest.mark.parametrize("payload", [{}, {"message": "   "}, {"message": 3}])
def test_invalid_chat_message_is_rejected_before_any_write(client, limits, payload):
    entry_id = _write_entry(client)
    db = client.app.state.db
    session_id = db.execute("INSERT INTO chat_session (title) VALUES ('s')").lastrowid
    for url in ("/chat/message", f"/chat/{session_id}/message", f"/entry/{entry_id}/chat"):
        assert client.post(url, json=payload).status_code == 422
    assert db.execute("SELECT COUNT(*) FROM chat_message").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM generation_lease").fetchone()[0] == 0


@pytest.mark.parametrize("payload", [{}, {"title": " "}, {"title": "x" * 161}])
def test_invalid_rename_is_rejected(client, payload):
    db = client.app.state.db
    session_id = db.execute("INSERT INTO chat_session (title) VALUES ('kept')").lastrowid
    assert client.post(f"/chat/{session_id}/rename", json=payload).status_code == 422
    assert db.execute("SELECT title FROM chat_session").fetchone()["title"] == "kept"


# REL-1: the model finishing without any text is a failure, never a stored blank result.
async def test_completion_without_text_raises(monkeypatch):
    from copilot.generated.session_events import AssistantIdleData, AssistantMessageDeltaData

    from test_llm_stream_completion import _make_fake_copilot

    monkeypatch.setattr(llm_module, "_client", None)
    fake, _record = _make_fake_copilot([
        AssistantMessageDeltaData(delta_content="  \n", message_id="m"), AssistantIdleData(),
    ])
    monkeypatch.setattr(llm_module, "CopilotClient", fake)
    with pytest.raises(llm_module.EmptyCompletionError):
        [token async for token in llm_module.stream_completion("s", "u", "m")]


# REL-2: resending after a failed reply reuses the unanswered turn instead of duplicating it.
def test_retrying_a_failed_entry_turn_does_not_duplicate_it(client, limits, monkeypatch):
    entry_id = _write_entry(client)
    _fail_replies(monkeypatch)
    _post_ignoring_stream_error(client, f"/entry/{entry_id}/chat", {"message": "why"})
    seen = []
    _succeed_replies(monkeypatch, seen)
    client.post(f"/entry/{entry_id}/chat", json={"message": "why"})
    rows = client.app.state.db.execute("SELECT role, content FROM chat_message ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [("user", "why"), ("assistant", "answer")]
    assert seen[0].user_content == "why"


def test_an_answered_question_may_be_asked_again(client, limits, monkeypatch):
    entry_id = _write_entry(client)
    _succeed_replies(monkeypatch)
    for _ in range(2):
        client.post(f"/entry/{entry_id}/chat", json={"message": "why"})
    assert client.app.state.db.execute("SELECT COUNT(*) FROM chat_message").fetchone()[0] == 4


# REL-3: a new Conversation announces its ID first, so a retry continues it.
def test_new_conversation_announces_its_session_before_the_first_token(client, limits, monkeypatch):
    _succeed_replies(monkeypatch)
    text = client.post("/chat/message", json={"message": "hi"}).text
    assert text.index("event: session") < text.index("event: token")
    frame = next(f for f in text.split("\n\n") if f.startswith("event: session"))
    payload = json.loads(frame.split("data: ", 1)[1])
    session_id = client.app.state.db.execute("SELECT id FROM chat_session").fetchone()["id"]
    assert payload == {"session_id": session_id}


# REL-4: a slow title model must not hold a finished reply hostage.
def test_stalled_title_does_not_block_a_finished_reply(client, limits, monkeypatch):
    import asyncio

    import unflincher.routes.chat as chat_module

    async def _stream(envelope):
        if envelope.target_kind == "conversation_title":
            await asyncio.sleep(3600)
        yield "answer"

    monkeypatch.setattr(llm_module, "stream_completion_envelope", _stream)
    monkeypatch.setattr(chat_module, "_TITLE_GRACE_SECONDS", 0.01)
    assert "event: done" in client.post("/chat/message", json={"message": "hi"}).text
    assert client.app.state.db.execute("SELECT COUNT(*) FROM generation_lease").fetchone()[0] == 0


# REL-5: the lease is released even when the connection dies on the very first send.
async def test_cleanup_runs_when_the_first_send_fails():
    calls = []

    async def body():
        yield {"event": "token", "data": "x"}

    async def send(message):
        raise RuntimeError("socket gone")

    async def receive():
        import asyncio

        await asyncio.sleep(3600)

    response = sse_response(body(), cleanup=lambda: calls.append(1))
    with pytest.raises(BaseException):
        await response({"type": "http", "method": "POST"}, receive, send)
    assert calls == [1]


# FUNC-2: there is nothing to synthesize in an empty archive, so no model call is made.
def test_empty_archive_refuses_archive_wide_generation(client, limits, monkeypatch):
    seen = []
    _succeed_replies(monkeypatch, seen)
    for url, body in (
        ("/report/generate", None),
        ("/workshop/apply-all", {"draft_prompt": "x", "model": "claude-sonnet-4.6"}),
    ):
        response = client.post(url, json=body)
        assert response.status_code == 409
        assert response.json()["detail"]["reason"] == "empty_archive"
    assert seen == []
    assert 'id="run-report" class="button button--accent" type="button" disabled' in client.get("/report").text


# DATA-3: report history order is by result ID, matching which report is "current".
def test_report_versions_written_in_the_same_second_are_newest_first(client):
    db = client.app.state.db
    for _ in range(3):
        db.execute(
            "INSERT INTO aggregate_report (prompt_version_id, model, body_text, covered_entry_count, "
            "status, created_at) VALUES (1, 'm', 'b', 1, 'ok', '2026-01-01 00:00:00')"
        )
    body = client.get("/report").text
    assert body.index('href="/report/3"') < body.index('href="/report/2"') < body.index('href="/report/1"')


# UX-1: an entry without a title is still recognizable everywhere it is listed.
def test_untitled_entry_is_labelled_by_its_opening_words(client):
    entry_id = _write_entry(client, title="", content="A quiet walk\n\nmore")
    for url in ("/", f"/entry/{entry_id}", "/workshop"):
        assert "A quiet walk" in client.get(url).text.split("diary-prose")[0]


# UX-2: an owner ahead of UTC never sees a negative day count.
def test_recency_note_never_counts_backwards(client):
    from datetime import datetime, timedelta, timezone

    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    _write_entry(client, entry_date=tomorrow)
    body = client.get("/new").text
    assert "-1 days" not in body


# UX-3: the language choice survives closing the browser.
def test_language_cookie_is_persistent(client):
    response = client.post("/workshop/language", json={"lang": "ja"})
    assert "max-age=" in response.headers["set-cookie"].lower()


# SEC-1
def test_security_headers_on_pages(client):
    headers = client.get("/").headers
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    assert "script-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["cache-control"] == "private, no-cache"


def _export(path, rows, header=IMPORT_HEADER, sheet="日记"):
    workbook = openpyxl.Workbook()
    workbook.active.title = sheet
    if header:
        workbook.active.append(header)
    for row in rows:
        workbook.active.append(row)
    workbook.save(path)
    return str(path)


@pytest.fixture
def conn(tmp_path):
    connection = get_connection(str(tmp_path / "import.db"))
    init_schema(connection)
    yield connection
    connection.close()


# DATA-4: running the importer twice must not double the archive.
def test_reimporting_the_same_export_adds_nothing(tmp_path, conn):
    rows = [
        ["a", "https://www.douban.com/note/1/", "2020-01-01 10:00:00", None, "<p>a</p>"],
        ["no link", None, "2020-01-02 10:00:00", None, "<p>b</p>"],
    ]
    path = _export(tmp_path / "x.xlsx", rows)
    assert import_excel(path, conn) == 2
    assert import_excel(path, conn) == 0
    rows.append(["c", "https://www.douban.com/note/3/", "2020-01-03 10:00:00", None, "<p>c</p>"])
    assert import_excel(_export(tmp_path / "y.xlsx", rows), conn) == 1


# DATA-5: a bad date fails loudly with its row and imports nothing.
@pytest.mark.parametrize("created", [None, "someday", "20260305"])
def test_import_rejects_an_unreadable_date(tmp_path, conn, created):
    path = _export(tmp_path / "x.xlsx", [
        ["ok", None, "2020-01-01 10:00:00", None, "a"], ["bad", None, created, None, "b"],
    ])
    with pytest.raises(ImportFormatError, match="row 3"):
        import_excel(path, conn)
    assert conn.execute("SELECT COUNT(*) FROM diary_entry").fetchone()[0] == 0


def test_import_reports_an_unusable_workbook(tmp_path, conn, capsys):
    from unflincher.cli import main

    not_excel = tmp_path / "x.xlsx"
    not_excel.write_text("hello")
    for path in (
        str(not_excel),
        _export(tmp_path / "sheet.xlsx", [], sheet="Sheet1"),
        _export(tmp_path / "empty.xlsx", [], header=None),
    ):
        with pytest.raises(ImportFormatError):
            import_excel(path, conn)
        assert main(["import", "--excel", path, "--db", str(tmp_path / "cli.db")]) == 1
        assert "Import failed" in capsys.readouterr().err


# SEC-2: the signing-key lookup does blocking network I/O and must not stall the event loop.
async def test_access_key_lookup_runs_off_the_event_loop():
    import threading

    from unflincher.auth import AccessJWTMiddleware

    used = []

    class _Jwks:
        def get_signing_key_from_jwt(self, token):
            import jwt

            used.append(threading.current_thread())
            raise jwt.PyJWTError("no key")

    middleware = AccessJWTMiddleware(
        None, types.SimpleNamespace(require_access_auth=True), jwks_client=_Jwks()
    )
    from starlette.requests import Request

    request = Request({
        "type": "http", "method": "GET", "path": "/",
        "headers": [(b"cf-access-jwt-assertion", b"x")],
    })
    assert (await middleware.dispatch(request, None)).status_code == 403
    assert used[0] is not threading.main_thread()


# OPS-1: the documented Access bootstrap must actually send the token it loads.
def test_access_bootstrap_script_sends_its_token():
    from pathlib import Path

    script = (Path(__file__).parents[1] / "deploy/create-access-unflincher-app.sh").read_text()
    assert script.count('-H "Authorization: Bearer ${TOKEN}"') == 2
    assert "******" not in script


# UX-10: leaving Prompt Workshop must not lose a batch, or the retry buttons for its failures.
def test_workshop_shows_an_unfinished_batch_when_it_is_opened_again(client):
    from legacy_jobs import start_legacy_regen_job

    db = client.app.state.db
    entry_id = _write_entry(client)
    prompt_id = db.execute("SELECT id FROM persona_prompt WHERE is_active = 1").fetchone()["id"]
    progress = lambda job_id: f'hx-get="/workshop/jobs/{job_id}/progress"'

    assert 'id="regen-progress"' not in client.get("/workshop").text
    job_id = start_legacy_regen_job(db, prompt_id, [entry_id])
    assert progress(job_id) in client.get("/workshop").text

    db.execute("UPDATE regen_job_item SET status = 'ok' WHERE job_id = ?", (job_id,))
    db.execute("UPDATE regen_job SET status = 'done' WHERE id = ?", (job_id,))
    assert 'id="regen-progress"' not in client.get("/workshop").text

    db.execute(
        "UPDATE regen_job_item SET status = 'failed', error = 'x' WHERE job_id = ? "
        "AND entry_id = ?", (job_id, entry_id),
    )
    page = client.get("/workshop").text
    assert "data-generation-retry" in page
    assert progress(job_id) not in page


def test_workshop_does_not_present_a_single_reflection_as_a_batch(client):
    from legacy_jobs import start_legacy_regen_job

    db = client.app.state.db
    entry_id = _write_entry(client)
    prompt_id = db.execute("SELECT id FROM persona_prompt WHERE is_active = 1").fetchone()["id"]
    start_legacy_regen_job(db, prompt_id, [entry_id], report=False)
    assert 'id="regen-progress"' not in client.get("/workshop").text
