"""The reading flow: home, archive search, moving between entries, evidence, and one-off Perspectives."""
import json
import re

import pytest

from unflincher.db import ensure_preset_prompt_version, get_active_prompt, get_neighbor_entry_ids


def _entry(db, title, text, day):
    return db.execute(
        "INSERT INTO diary_entry (title, content_html_raw, content_html, content_text, entry_date, source) "
        "VALUES (?, ?, ?, ?, ?, 'manual')", (title, text, f"<p>{text}</p>", text, day),
    ).lastrowid


def _reflect(db, entry_id, body, score=50):
    db.execute(
        "INSERT INTO entry_commentary (entry_id, prompt_version_id, model, body_text, status) "
        "VALUES (?, ?, 'm', ?, 'ok')",
        (entry_id, get_active_prompt(db)["id"], f'{body}\n\n[wellbeing-score]: # "{score}"'),
    )


def _quote_links(body):
    return json.loads(re.search(r'<script id="quote-links"[^>]*>(.*?)</script>', body, re.S).group(1))


def test_home_opens_the_newest_entry_once_something_was_generated(client):
    db = client.app.state.db
    assert client.get("/", follow_redirects=False).status_code == 200
    older = _entry(db, "Older", "one", "2024-01-01")
    assert 'data-role="onboarding-panel"' in client.get("/").text
    newest = _entry(db, "Newest", "two", "2024-02-01")
    _entry(db, "Late import", "three", "2020-01-01")
    _reflect(db, older, "Noted.")
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == f"/entry/{newest}"


def test_archive_search_matches_title_text_and_date_literally(client):
    db = client.app.state.db
    _entry(db, "Kettle", "still warm", "2024-03-02")
    _entry(db, "Harbour", "100% certain", "2023-05-06")
    find = lambda query: re.findall(  # noqa: E731
        r'class="finder-title">([^<]+)<', client.get("/archive/search", params={"q": query}).text
    )
    assert find("kettle") == ["Kettle"]
    assert find("WARM") == ["Kettle"]
    assert find("2023-") == ["Harbour"]
    assert find("%") == ["Harbour"]
    assert find("_") == []
    assert find("") == ["Kettle", "Harbour"]
    assert "No entries match" in client.get("/archive/search?q=absent").text


def test_archive_page_keeps_the_query_and_escapes_it(client):
    db = client.app.state.db
    _entry(db, "Kettle", "still warm", "2024-03-02")
    body = client.get("/archive", params={"q": '"><b>'}).text
    assert "<b>" not in body
    assert "No entries match" in body
    assert 'value="warm"' in client.get("/archive?q=warm").text


def test_neighbours_follow_date_then_id(client):
    db = client.app.state.db
    first = _entry(db, "a", "a", "2024-01-01")
    second = _entry(db, "b", "b", "2024-01-01")
    third = _entry(db, "c", "c", "2023-01-01")
    assert get_neighbor_entry_ids(db, first, "2024-01-01") == (third, second)
    assert get_neighbor_entry_ids(db, third, "2023-01-01") == (None, first)
    body = client.get(f"/entry/{second}").text
    assert f'href="/entry/{first}" rel="prev"' in body
    assert "data-newer" not in body


def test_a_reflection_is_never_linked_to_a_later_entry(client):
    db = client.app.state.db
    earlier = _entry(db, "Earlier", "I will wait for spring", "2023-01-01")
    entry_id = _entry(db, "Now", "The clay was cold", "2024-01-01")
    _entry(db, "Later", "The oven cracked twice", "2025-01-01")
    _reflect(db, entry_id, "“The clay was cold”, “wait for spring”, “oven cracked twice”.")
    assert _quote_links(client.get(f"/entry/{entry_id}").text) == [
        {"text": "The clay was cold", "entry": entry_id, "day": "2024-01-01", "date": "2024.01"},
        {"text": "wait for spring", "entry": earlier, "day": "2023-01-01", "date": "2023.01"},
    ]


def test_quote_data_cannot_close_its_script_block(client):
    db = client.app.state.db
    text = "see </script><b>here</b> now"
    entry_id = _entry(db, "Now", text, "2024-01-01")
    _reflect(db, entry_id, f"“{text}”")
    body = client.get(f"/entry/{entry_id}").text
    assert _quote_links(body)[0]["text"] == text


def test_peek_returns_one_entry(client):
    entry_id = _entry(client.app.state.db, "Kettle", "still warm", "2024-03-02")
    body = client.get(f"/entry/{entry_id}/peek").text
    assert "<h2>Kettle</h2>" in body
    assert "<p>still warm</p>" in body
    assert "<html" not in body
    assert client.get("/entry/9999/peek").status_code == 404


def test_another_perspective_applies_to_one_reflection_only(client, monkeypatch):
    from unflincher import regen_enqueue
    from unflincher.perspectives import get_preset

    db = client.app.state.db
    entry_id = _entry(db, "Kettle", "still warm", "2024-03-02")
    active = get_active_prompt(db)["id"]
    calls = []

    async def fake_enqueue(conn, **arguments):
        calls.append(arguments)
        return 1

    async def no_work(self, job_id):
        pass

    monkeypatch.setattr(regen_enqueue, "enqueue_single_entry_job", fake_enqueue)
    monkeypatch.setattr("unflincher.routes.entry.BatchWorker.run_job", no_work)
    client.post(f"/entry/{entry_id}/commentary")
    client.post(f"/entry/{entry_id}/commentary", json={"perspective": "coach"})
    client.post(f"/entry/{entry_id}/commentary", json={"perspective": "coach"})

    assert calls[0]["prompt_version_id"] == active
    assert calls[1]["persona_text"] == get_preset("coach").prompt
    assert calls[1]["prompt_version_id"] == calls[2]["prompt_version_id"] != active
    assert get_active_prompt(db)["id"] == active
    refused = client.post(f"/entry/{entry_id}/commentary", json={"perspective": "oracle"})
    assert refused.status_code == 422


def test_preset_versions_are_reused_per_model(client):
    db = client.app.state.db
    first = ensure_preset_prompt_version(db, "coach", "m1")
    assert ensure_preset_prompt_version(db, "coach", "m1") == first
    assert ensure_preset_prompt_version(db, "coach", "m2") != first


@pytest.mark.parametrize("months", [3, 4])
def test_the_report_shows_the_curve_once_four_months_have_scores(client, months):
    db = client.app.state.db
    for month in range(1, months + 1):
        _reflect(db, _entry(db, "Kettle", "warm", f"2024-{month:02d}-02"), "Noted.", 40 + month)
    db.execute(
        "INSERT INTO aggregate_report (prompt_version_id, model, body_text, covered_entry_count, status) "
        "VALUES (?, 'm', '# You kept going.', ?, 'ok')", (get_active_prompt(db)["id"], months),
    )
    body = client.get("/report").text
    assert "<h1>You kept going.</h1>" in body
    assert ('class="wellbeing-curve"' in body) is (months == 4)


def test_a_reply_shows_the_journal_passages_it_quotes_beside_it(client):
    db = client.app.state.db
    entry_id = _entry(db, "Kettle", "The kettle was <still> warm at noon", "2024-03-02")
    session_id = db.execute("INSERT INTO chat_session (title) VALUES ('t')").lastrowid
    for role, content in (
        ("user", "“was <still> warm”?"), ("assistant", "You wrote “was <still> warm”."), ("assistant", "Nothing quoted."),
    ):
        db.execute(
            "INSERT INTO chat_message (thread_kind, session_id, role, content) VALUES ('general', ?, ?, ?)",
            (session_id, role, content),
        )
    db.commit()
    body = client.get(f"/chat/{session_id}").text
    assert body.count('class="message-evidence"') == 1
    assert f'href="/entry/{entry_id}" data-peek="{entry_id}"' in body
    assert "<span>The kettle </span><q>was &lt;still&gt; warm</q><span> at noon</span>" in body
