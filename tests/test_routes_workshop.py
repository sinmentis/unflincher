import html
import re
from types import SimpleNamespace

import pytest

import unflincher.llm as llm_module
from legacy_jobs import start_legacy_regen_job
from unflincher.db import set_active_prompt
from unflincher.i18n import t
from unflincher.llm import get_model_max_prompt_tokens as _real_model_limit
from unflincher.llm import validate_selected_model as _real_validate_selected_model


@pytest.fixture(autouse=True)
def _fake_model_limit(monkeypatch):
    """Every workshop route that generates (preview, apply-all, retry) now preflights against
    get_model_max_prompt_tokens() before opening SSE or enqueueing -- fake it so tests never need
    a real Copilot client just to pass preflight. Also fakes the typed-contract's model-existence
    validation (llm.validate_selected_model) to accept ANY model by default, so tests that pass
    an arbitrary model string (unrelated to model-validation itself) never need a real Copilot
    client either; the small number of tests that DO exercise the real validation semantics
    (unsupported id / catalog outage) restore the real function via monkeypatch."""
    async def _fake_limit(model):
        return 200_000
    monkeypatch.setattr(llm_module, "get_model_max_prompt_tokens", _fake_limit)

    async def _accept_any_model(model, active_model):
        return None
    monkeypatch.setattr(llm_module, "validate_selected_model", _accept_any_model)


async def _fake_preview_tokens(*args, **kwargs):
    for t in ["预览：", "这版语气", "更温和"]:
        yield t


def _seed_entries(db):
    return [
        db.execute(
            "INSERT INTO diary_entry (title, content_html_raw, content_html, content_text, "
            "entry_date, source) VALUES (?, '<p>x</p>', '<p>x</p>', 'x', '2026-01-01', 'import')",
            (f"日记{i}",),
        ).lastrowid
        for i in range(2)
    ]


def test_workshop_page_shows_active_prompt_and_entry_dropdown(client, monkeypatch):
    async def _fake_models():
        return [("test-model", "Test Model")]
    monkeypatch.setattr(llm_module, "list_available_models", _fake_models)

    db = client.app.state.db
    _seed_entries(db)

    response = client.get("/workshop")

    assert response.status_code == 200
    assert "Use the Analyst perspective." in response.text  # fresh-install Analyst seed
    assert "日记0" in response.text and "日记1" in response.text


def test_workshop_renders_draft_test_commit_stages(client):
    body = client.get("/workshop").text
    assert 'data-workshop-stage="draft"' in body
    assert 'data-workshop-stage="test"' in body
    assert 'data-workshop-stage="commit"' in body
    assert 'id="apply-all-confirmation"' in body
    assert 'id="workshop-notice"' in body
    assert 'src="/static/js/workshop.js?v=' in body
    assert "<script>" not in body


def test_workshop_renders_balanced_draft_test_commit_stages(client):
    body = client.get("/workshop").text
    assert 'class="workshop-layout"' in body
    assert 'data-role="primary-task"' in body
    assert 'data-workshop-stage="draft"' in body
    assert 'data-workshop-stage="test"' in body
    assert 'data-workshop-stage="commit"' in body
    assert 'data-role="test-preview"' in body
    assert 'id="apply-all-confirmation"' in body
    assert 'id="workshop-notice"' in body
    assert 'src="/static/js/workshop.js?v=' in body


def test_workshop_merges_model_and_language_into_one_settings_row(client, monkeypatch):
    async def _fake_models():
        return [("test-model", "Test Model")]
    monkeypatch.setattr(llm_module, "list_available_models", _fake_models)

    body = client.get("/workshop").text

    assert 'class="workshop-settings-row"' in body
    assert body.count('class="workshop-setting-field"') == 2
    # Both selects still live inside the merged row, keeping their IDs so workshop.js's
    # existing querySelectors keep working untouched.
    settings_row = body[body.index('class="workshop-settings-row"'):body.index('id="refresh-models"')]
    assert 'id="model-select"' in settings_row
    assert 'id="lang-select"' in settings_row
    # Refresh-models moved below the merged grid, full width.
    assert body.index('id="refresh-models"') > body.index('class="workshop-settings-row"')


def test_workshop_preview_stream_uses_the_analysis_prose_card_style(client):
    body = client.get("/workshop").text
    preview_tag = re.search(r'<div\b[^>]*\bid="preview-stream"[^>]*>', body).group(0)
    assert "analysis-prose" in preview_tag


def test_workshop_apply_all_shows_blast_radius_with_real_entry_count(client):
    db = client.app.state.db
    _seed_entries(db)  # 2 entries

    body = client.get("/workshop").text

    assert 'class="workshop-blast-radius"' in body
    assert "2 Entry Reflections + the Life Report" in body


def test_job_progress_uses_progress_rail(client):
    db = client.app.state.db
    prompt_id = db.execute("SELECT id FROM persona_prompt WHERE is_active = 1").fetchone()["id"]
    job_id = db.execute(
        "INSERT INTO regen_job (prompt_version_id, status) VALUES (?, 'done')",
        (prompt_id,),
    ).lastrowid
    db.execute(
        "INSERT INTO regen_job_item "
        "(job_id, target_type, entry_id, status, error) "
        "VALUES (?, 'aggregate_report', NULL, 'failed', 'boom')",
        (job_id,),
    )
    body = client.get(f"/workshop/jobs/{job_id}/progress").text
    assert 'class="progress-rail"' in body
    assert 'aria-live="polite"' in body
    assert 'id="regen-progress"' in body
    assert 'data-progress-bucket="10"' in body


def test_test_run_streams_but_writes_nothing_to_db(client, monkeypatch):
    monkeypatch.setattr(llm_module, "stream_completion_envelope", _fake_preview_tokens)
    db = client.app.state.db
    entry_ids = _seed_entries(db)

    before_prompts = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]
    before_commentary = db.execute("SELECT COUNT(*) AS n FROM entry_commentary").fetchone()["n"]

    response = client.post(
        "/workshop/test-run",
        json={"draft_prompt": "一个完全不同的草稿人设", "entry_id": entry_ids[0]},
    )

    assert response.status_code == 200
    # SSE frames separate every token, so the full concatenation never appears contiguously in
    # the raw body (rubber-duck correction #4). Assert the last token + terminal event instead.
    assert "更温和" in response.text
    assert "event: done" in response.text

    after_prompts = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]
    after_commentary = db.execute("SELECT COUNT(*) AS n FROM entry_commentary").fetchone()["n"]
    assert after_prompts == before_prompts
    assert after_commentary == before_commentary


async def _fake_markdown_tokens(*args, **kwargs):
    # Split across chunks the way a real streamed response would be -- the bold marker's closing
    # ** lands in a later token than its opening **, so this also proves the fix accumulates the
    # FULL text before rendering, rather than trying to markdown-render token-by-token.
    for t in ["**重点", "在这里**\n\n第二段。"]:
        yield t


def test_test_run_done_event_carries_rendered_markdown_html(client, monkeypatch):
    # Regression test: the workshop preview never reloads the page (unlike entry commentary/chat,
    # general chat, and the report page, which all call location.reload() and get a fresh
    # server-rendered pass) -- so if this route's `done` event doesn't hand back real HTML, the
    # preview is stuck showing raw markdown source (literal `**`) forever, and per the client-side
    # bug this fix also closes, it visually collapses once streaming ends because nothing ever
    # gives it real paragraph markup to replace the plain-text/pre-wrap rendering.
    monkeypatch.setattr(llm_module, "stream_completion_envelope", _fake_markdown_tokens)
    db = client.app.state.db
    entry_ids = _seed_entries(db)

    response = client.post(
        "/workshop/test-run",
        json={"draft_prompt": "草稿", "entry_id": entry_ids[0]},
    )

    assert response.status_code == 200
    # The `done` event's JSON payload must contain sanitized HTML with the bold/paragraph markup
    # rendered -- not the literal `**` markdown source. (The raw `**重点` DOES legitimately appear
    # earlier in the SSE body -- that's the individual streamed `token` events, unrendered by
    # design while still in flight. Only the final `done` frame's payload is asserted here.)
    done_frame = response.text.split("event: done\n", 1)[1]
    assert "<strong>重点在这里</strong>" in done_frame
    assert "<p>第二段。</p>" in done_frame
    assert "**重点" not in done_frame


def test_test_run_excludes_entries_written_after_the_target(client, monkeypatch):
    captured = {}

    async def fake_stream(envelope):
        captured["user_content"] = envelope.user_content
        captured["system_content"] = envelope.system_content
        yield "x"

    monkeypatch.setattr(llm_module, "stream_completion_envelope", fake_stream)
    db = client.app.state.db
    entry_ids = _seed_entries(db)

    client.post("/workshop/test-run", json={"draft_prompt": "草稿", "entry_id": entry_ids[0]})

    # Preview must use the same as-of context as persisted Entry Reflections.
    assert "日记0" in captured["user_content"]
    assert "日记1" not in captured["user_content"]
    assert captured["system_content"].startswith("草稿")


def test_apply_creates_new_active_prompt_version_without_generating(client, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("apply must not call the LLM")
    monkeypatch.setattr(llm_module, "stream_completion_envelope", _boom)
    db = client.app.state.db

    response = client.post("/workshop/apply", json={"draft_prompt": "新的正式人设", "model": "claude-sonnet-4.6"})

    assert response.status_code == 200
    active = db.execute("SELECT body_text FROM persona_prompt WHERE is_active = 1").fetchone()
    assert active["body_text"] == "新的正式人设"


def _dispatch_by_target(entry_commentary_gen, report_gen):
    """Build one fake stream_completion_envelope that routes to entry_commentary_gen(envelope) or
    report_gen(envelope) based on envelope.target_kind -- needed since apply-all/job-progress
    tests fake both target types through the SAME monkeypatched low-level function."""
    async def _fake(envelope):
        gen = entry_commentary_gen if envelope.target_kind == "entry_commentary" else report_gen
        async for tok in gen(envelope):
            yield tok
    return _fake


async def _fake_gen_ok(envelope):
    yield f'锐评-{envelope.target_id}\n\n[wellbeing-score]: # "73"'


async def _fake_report_ok(envelope):
    yield "报告"


def test_apply_all_processes_every_current_entry_not_a_fixed_count(client, monkeypatch):
    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(_fake_gen_ok, _fake_report_ok)
    )
    db = client.app.state.db
    entry_ids = _seed_entries(db)  # 2 entries from the earlier fixture helper
    # add a THIRD entry after the fixture helper's 2, proving apply-to-all isn't hardcoded
    third_id = db.execute(
        "INSERT INTO diary_entry (title, content_html_raw, content_html, content_text, "
        "entry_date, source) VALUES ('日记2', '<p>x</p>', '<p>x</p>', 'x', '2026-01-03', 'import')"
    ).lastrowid

    response = client.post("/workshop/apply-all")
    assert response.status_code == 200
    job_id = response.json()["job_id"]

    for eid in [*entry_ids, third_id]:
        row = db.execute(
            "SELECT status FROM entry_commentary WHERE entry_id = ?", (eid,)
        ).fetchone()
        assert row["status"] == "ok"
    job = db.execute("SELECT status FROM regen_job WHERE id = ?", (job_id,)).fetchone()
    assert job["status"] == "done"


def test_apply_all_rejects_concurrent_job(client):
    db = client.app.state.db
    _seed_entries(db)

    # Directly create a running job to simulate "one already in flight" — start_legacy_regen_job
    # alone is enough to hold the single-flight lock; no need to race a real background task.
    from unflincher.db import get_active_prompt
    active_prompt = get_active_prompt(db)
    start_legacy_regen_job(db, active_prompt["id"], [1])

    response = client.post("/workshop/apply-all")
    assert response.status_code == 409


def test_apply_and_regenerate_atomically_activates_prompt_used_by_job(client, monkeypatch):
    generation_inputs = []

    async def fake_stream(envelope):
        generation_inputs.append((envelope.system_content, envelope.model))
        yield f"take-{envelope.target_kind}"

    monkeypatch.setattr(llm_module, "stream_completion_envelope", fake_stream)
    db = client.app.state.db
    _seed_entries(db)

    response = client.post(
        "/workshop/apply-all",
        json={"draft_prompt": "atomic prompt", "model": "test-model"},
    )

    assert response.status_code == 200
    active = db.execute(
        "SELECT id, body_text, model FROM persona_prompt WHERE is_active = 1"
    ).fetchone()
    job = db.execute(
        "SELECT prompt_version_id FROM regen_job WHERE id = ?",
        (response.json()["job_id"],),
    ).fetchone()
    assert active["body_text"] == "atomic prompt"
    assert active["model"] == "test-model"
    assert job["prompt_version_id"] == active["id"]
    assert all(system_content.startswith("atomic prompt") for system_content, _ in generation_inputs)
    assert all(model == "test-model" for _, model in generation_inputs)


def test_apply_and_regenerate_busy_rejection_does_not_save_prompt(client):
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    original = db.execute(
        "SELECT id, body_text, model FROM persona_prompt WHERE is_active = 1"
    ).fetchone()
    before_count = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]
    start_legacy_regen_job(db, original["id"], entry_ids)

    response = client.post(
        "/workshop/apply-all",
        json={"draft_prompt": "must roll back", "model": "other-model"},
    )

    assert response.status_code == 409
    active = db.execute(
        "SELECT id, body_text, model FROM persona_prompt WHERE is_active = 1"
    ).fetchone()
    after_count = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]
    assert dict(active) == dict(original)
    assert after_count == before_count


def test_job_progress_reports_counts_and_failed_items(client, monkeypatch):
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    failing_entry_id = entry_ids[1]  # "日记1"

    async def fake_gen(envelope):
        if envelope.target_id == str(failing_entry_id):
            raise RuntimeError("boom")
        yield "ok"

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(fake_gen, _fake_report_ok)
    )

    job_id = client.post("/workshop/apply-all").json()["job_id"]
    body = client.get(f"/workshop/jobs/{job_id}/progress").text

    assert "1 failed" in body
    assert "Retry" in body


def test_retry_failed_item_reopens_job_and_succeeds(client, monkeypatch):
    # Track attempts per entry id so "日记1 fails the FIRST time it is generated, succeeds on
    # retry" holds regardless of the order the worker happens to process items in. (A shared
    # global call counter would be order-dependent: the worker deterministically processes 日记0
    # before 日记1, so 日记1's first attempt is call #2, and a `<= 1` guard would never fire.)
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    failing_entry_id = entry_ids[1]  # "日记1"
    attempts = {}

    async def fake_gen(envelope):
        attempts[envelope.target_id] = attempts.get(envelope.target_id, 0) + 1
        if envelope.target_id == str(failing_entry_id) and attempts[envelope.target_id] == 1:
            raise RuntimeError("boom")
        yield 'recovered\n\n[wellbeing-score]: # "73"'

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(fake_gen, _fake_report_ok)
    )

    job_id = client.post("/workshop/apply-all").json()["job_id"]
    failed_item = db.execute(
        "SELECT id, entry_id FROM regen_job_item WHERE job_id=? AND status='failed'", (job_id,)
    ).fetchone()

    response = client.post(f"/workshop/jobs/{job_id}/item/{failed_item['id']}/retry")

    assert response.status_code == 200
    row = db.execute(
        "SELECT status FROM entry_commentary WHERE entry_id = ? ORDER BY created_at DESC LIMIT 1",
        (failed_item["entry_id"],),
    ).fetchone()
    assert row["status"] == "ok"


def test_retry_returns_progress_fragment_not_json(client, monkeypatch):
    # A failed item must exist to retry, so 日记1 fails on its first generation.
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    failing_entry_id = entry_ids[1]  # "日记1"
    attempts = {}

    async def fake_gen(envelope):
        attempts[envelope.target_id] = attempts.get(envelope.target_id, 0) + 1
        if envelope.target_id == str(failing_entry_id) and attempts[envelope.target_id] == 1:
            raise RuntimeError("boom")
        yield 'recovered\n\n[wellbeing-score]: # "73"'

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(fake_gen, _fake_report_ok)
    )

    job_id = client.post("/workshop/apply-all").json()["job_id"]
    failed_item = db.execute(
        "SELECT id FROM regen_job_item WHERE job_id=? AND status='failed'", (job_id,)
    ).fetchone()

    response = client.post(f"/workshop/jobs/{job_id}/item/{failed_item['id']}/retry")

    assert response.status_code == 200
    # Retry must return the SAME html progress fragment the GET progress route returns, NOT the
    # old `{"status": "retrying"}` JSON that replaced the whole panel and stopped polling.
    assert response.headers["content-type"].startswith("text/html")
    assert 'id="regen-progress"' in response.text
    # The job was reopened to 'running', so the fragment re-carries the 2s polling trigger and
    # htmx keeps polling instead of freezing on stale content.
    assert "hx-trigger" in response.text
    assert "every 2s" in response.text
    # Structural parity with the GET progress fragment (same counts line), never raw JSON.
    assert "queued" in response.text
    assert '"status"' not in response.text


def test_workshop_page_shows_model_select_with_active_model_selected(client, monkeypatch):
    async def _fake_models():
        return [("gpt-5.5", "GPT-5.5"), ("claude-opus-4.8", "Claude Opus 4.8")]
    monkeypatch.setattr(llm_module, "list_available_models", _fake_models)

    db = client.app.state.db
    _seed_entries(db)
    from unflincher.db import set_active_prompt
    set_active_prompt(db, "人设", "gpt-5.5")

    response = client.get("/workshop")

    assert response.status_code == 200
    assert 'id="model-select"' in response.text
    assert "GPT-5.5" in response.text
    assert "Claude Opus 4.8" in response.text
    assert 'value="gpt-5.5" selected' in response.text


def test_workshop_page_shows_error_when_model_list_fetch_fails(client, monkeypatch):
    async def _failing_models():
        raise RuntimeError("Copilot client unavailable")
    monkeypatch.setattr(llm_module, "list_available_models", _failing_models)

    response = client.get("/workshop")

    assert response.status_code == 200
    assert 'id="model-notice"' in response.text
    assert 'data-tone="failed"' in response.text
    assert "Copilot client unavailable" in response.text
    # #model-select must exist in DOM even on error so JS handlers never get null
    assert 'id="model-select"' in response.text


def test_refresh_models_route_success(client, monkeypatch):
    async def _fake_refresh():
        return [("gpt-5.5", "GPT-5.5")]
    monkeypatch.setattr(llm_module, "refresh_available_models", _fake_refresh)

    response = client.post("/workshop/refresh-models")

    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_refresh_models_route_returns_409_when_busy(client, monkeypatch):
    async def _busy_refresh():
        raise RuntimeError("正在生成中，请稍后再刷新模型列表")
    monkeypatch.setattr(llm_module, "refresh_available_models", _busy_refresh)

    response = client.post("/workshop/refresh-models")

    assert response.status_code == 409
    assert "正在生成中" in response.json()["detail"]


def test_apply_saves_chosen_model(client, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("apply must not call the LLM")
    monkeypatch.setattr(llm_module, "stream_completion_envelope", _boom)
    db = client.app.state.db

    response = client.post(
        "/workshop/apply", json={"draft_prompt": "带模型的人设", "model": "claude-opus-4.7"}
    )

    assert response.status_code == 200
    active = db.execute(
        "SELECT body_text, model FROM persona_prompt WHERE is_active = 1"
    ).fetchone()
    assert active["body_text"] == "带模型的人设"
    assert active["model"] == "claude-opus-4.7"


def test_test_run_uses_explicit_model_override(client, monkeypatch):
    captured = {}

    async def fake_gen(envelope):
        captured["model"] = envelope.model
        yield "x"

    monkeypatch.setattr(llm_module, "stream_completion_envelope", fake_gen)
    db = client.app.state.db
    entry_ids = _seed_entries(db)

    client.post(
        "/workshop/test-run",
        json={"draft_prompt": "草稿", "entry_id": entry_ids[0], "model": "gpt-5.3-codex"},
    )

    # An explicit model in the body wins, letting the owner trial a model without persisting it.
    assert captured["model"] == "gpt-5.3-codex"
    # ...and the override is never written to a persona version.
    persisted = db.execute(
        "SELECT COUNT(*) AS n FROM persona_prompt WHERE model = 'gpt-5.3-codex'"
    ).fetchone()["n"]
    assert persisted == 0


def test_test_run_falls_back_to_active_model_when_not_specified(client, monkeypatch):
    captured = {}

    async def fake_gen(envelope):
        captured["model"] = envelope.model
        yield "x"

    monkeypatch.setattr(llm_module, "stream_completion_envelope", fake_gen)
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    from unflincher.db import set_active_prompt
    set_active_prompt(db, "人设", "claude-opus-4.8")

    client.post("/workshop/test-run", json={"draft_prompt": "草稿", "entry_id": entry_ids[0]})

    # No model in the body → fall back to the active persona's saved model.
    assert captured["model"] == "claude-opus-4.8"


def test_apply_all_uses_active_persona_model(client, monkeypatch):
    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(_fake_gen_ok, _fake_report_ok)
    )
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    from unflincher.db import set_active_prompt
    set_active_prompt(db, "人设X", "gpt-5.4-mini")

    client.post("/workshop/apply-all")

    row = db.execute(
        "SELECT model FROM entry_commentary WHERE entry_id = ?", (entry_ids[0],)
    ).fetchone()
    assert row["model"] == "gpt-5.4-mini"
    report = db.execute("SELECT model FROM aggregate_report WHERE status='ok'").fetchone()
    assert report["model"] == "gpt-5.4-mini"


def test_retry_uses_original_job_model_not_current_active(client, monkeypatch):
    # 日记1 fails on its first generation so there is a failed item to retry.
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    failing_entry_id = entry_ids[1]  # "日记1"
    attempts = {}

    async def fake_gen(envelope):
        attempts[envelope.target_id] = attempts.get(envelope.target_id, 0) + 1
        if envelope.target_id == str(failing_entry_id) and attempts[envelope.target_id] == 1:
            raise RuntimeError("boom")
        yield 'recovered\n\n[wellbeing-score]: # "73"'

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(fake_gen, _fake_report_ok)
    )

    from unflincher.db import set_active_prompt
    # The job runs under this persona/model...
    set_active_prompt(db, "人设A", "gpt-5.4")
    job_id = client.post("/workshop/apply-all").json()["job_id"]
    failed_item = db.execute(
        "SELECT id, entry_id FROM regen_job_item WHERE job_id=? AND status='failed'", (job_id,)
    ).fetchone()

    # ...then the active persona's model changes BEFORE the retry.
    set_active_prompt(db, "人设B", "gemini-3.1-pro-preview")

    client.post(f"/workshop/jobs/{job_id}/item/{failed_item['id']}/retry")

    # The retried item must record the ORIGINAL job's model, not today's active one.
    row = db.execute(
        "SELECT model FROM entry_commentary WHERE entry_id = ? ORDER BY created_at DESC LIMIT 1",
        (failed_item["entry_id"],),
    ).fetchone()
    assert row["model"] == "gpt-5.4"


def test_test_run_404_for_missing_entry_before_opening_sse(client):
    response = client.post(
        "/workshop/test-run", json={"draft_prompt": "草稿", "entry_id": 999999},
    )
    assert response.status_code == 404


def test_test_run_413_when_context_too_large(client, monkeypatch):
    async def _tiny_limit(model):
        return 1
    monkeypatch.setattr(llm_module, "get_model_max_prompt_tokens", _tiny_limit)

    db = client.app.state.db
    entry_ids = _seed_entries(db)

    response = client.post(
        "/workshop/test-run", json={"draft_prompt": "草稿" * 500, "entry_id": entry_ids[0]},
    )

    assert response.status_code == 413
    assert response.json()["detail"]["reason"] == "context_too_large"


def test_apply_all_413_writes_nothing_and_activates_no_prompt(client, monkeypatch):
    async def _tiny_limit(model):
        return 1
    monkeypatch.setattr(llm_module, "get_model_max_prompt_tokens", _tiny_limit)

    db = client.app.state.db
    _seed_entries(db)
    before_count = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post(
        "/workshop/apply-all", json={"draft_prompt": "草稿" * 500, "model": "test-model"},
    )

    assert response.status_code == 413
    assert response.json()["detail"]["reason"] == "context_too_large"
    assert db.execute("SELECT COUNT(*) AS n FROM regen_job").fetchone()["n"] == 0
    assert db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"] == before_count


def test_apply_all_releases_every_target_lease_after_success(client, monkeypatch):
    from unflincher.db import entry_target_key, get_lease_by_target, report_target_key

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(_fake_gen_ok, _fake_report_ok)
    )
    db = client.app.state.db
    entry_ids = _seed_entries(db)

    client.post("/workshop/apply-all")

    for entry_id in entry_ids:
        assert get_lease_by_target(db, entry_target_key(entry_id)) is None
    assert get_lease_by_target(db, report_target_key()) is None


def test_apply_all_409_when_an_entry_target_already_leased(client):
    from unflincher.db import acquire_lease, entry_target_key

    db = client.app.state.db
    entry_ids = _seed_entries(db)
    acquire_lease(db, entry_target_key(entry_ids[0]), "direct", "someone-else")

    response = client.post("/workshop/apply-all")

    assert response.status_code == 409
    assert response.json()["detail"]["reason"] == "target_busy"
    assert db.execute("SELECT COUNT(*) AS n FROM regen_job").fetchone()["n"] == 0


def test_retry_job_item_409_when_maintenance_locked(client, monkeypatch):
    from unflincher.db import set_maintenance_locked

    db = client.app.state.db
    _seed_entries(db)
    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(_fake_gen_ok, _fake_report_ok)
    )
    job_id = client.post("/workshop/apply-all").json()["job_id"]

    # Manufacture a failed item directly (this job actually succeeded) to exercise retry's
    # maintenance check in isolation.
    item = db.execute(
        "SELECT id FROM regen_job_item WHERE job_id = ? LIMIT 1", (job_id,)
    ).fetchone()
    db.execute("UPDATE regen_job_item SET status = 'failed' WHERE id = ?", (item["id"],))
    set_maintenance_locked(db, True)

    response = client.post(f"/workshop/jobs/{job_id}/item/{item['id']}/retry")

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "maintenance_locked"


def test_test_run_acquires_and_releases_request_lease_on_success(client, monkeypatch):
    monkeypatch.setattr(llm_module, "stream_completion_envelope", _fake_preview_tokens)
    db = client.app.state.db
    entry_ids = _seed_entries(db)

    response = client.post(
        "/workshop/test-run", json={"draft_prompt": "草稿", "entry_id": entry_ids[0]},
    )

    assert response.status_code == 200
    # No lease remains once the preview stream has finished.
    assert db.execute("SELECT COUNT(*) AS n FROM generation_lease").fetchone()["n"] == 0


def test_test_run_503_when_maintenance_locked_writes_no_lease(client):
    from unflincher.db import set_maintenance_locked

    db = client.app.state.db
    entry_ids = _seed_entries(db)
    set_maintenance_locked(db, True)

    response = client.post(
        "/workshop/test-run", json={"draft_prompt": "草稿", "entry_id": entry_ids[0]},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "maintenance_locked"
    assert db.execute("SELECT COUNT(*) AS n FROM generation_lease").fetchone()["n"] == 0


def test_test_run_404_releases_request_lease(client):
    db = client.app.state.db
    _seed_entries(db)

    response = client.post(
        "/workshop/test-run", json={"draft_prompt": "草稿", "entry_id": 999999},
    )

    assert response.status_code == 404
    assert db.execute("SELECT COUNT(*) AS n FROM generation_lease").fetchone()["n"] == 0


def test_test_run_uses_canonical_archive_order_for_same_date_entries(client, monkeypatch):
    captured = {}

    async def fake_stream(envelope):
        captured["user_content"] = envelope.user_content
        yield "x"

    monkeypatch.setattr(llm_module, "stream_completion_envelope", fake_stream)
    db = client.app.state.db
    # Two entries sharing the SAME entry_date, inserted in REVERSE of their intended (entry_date,
    # id) order -- id must be the deciding tiebreaker.
    later_id = db.execute(
        "INSERT INTO diary_entry (title, content_html_raw, content_html, content_text, "
        "entry_date, source) VALUES ('B在后', '<p>b</p>', '<p>b</p>', 'b', '2026-03-01', 'import')"
    ).lastrowid
    earlier_id = db.execute(
        "INSERT INTO diary_entry (title, content_html_raw, content_html, content_text, "
        "entry_date, source) VALUES ('A在前', '<p>a</p>', '<p>a</p>', 'a', '2026-03-01', 'import')"
    ).lastrowid
    assert earlier_id > later_id  # sanity: id order is the OPPOSITE of the desired output order

    client.post("/workshop/test-run", json={"draft_prompt": "草稿", "entry_id": earlier_id})

    assert captured["user_content"].index("B在后") < captured["user_content"].index("A在前")


def test_retry_job_item_rejects_when_job_not_done(client, monkeypatch):
    """A failed item cannot be retried while its owning job is still 'running' -- another worker
    may still be actively driving the rest of it; a second worker for the same job_id must never
    be scheduled."""
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    e2 = entry_ids[1]

    async def fake_gen(envelope):
        if envelope.target_id == str(e2):
            raise RuntimeError("boom")
        yield "ok"

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(fake_gen, _fake_report_ok)
    )
    job_id = client.post("/workshop/apply-all").json()["job_id"]
    failed_item = db.execute(
        "SELECT id FROM regen_job_item WHERE job_id = ? AND status = 'failed'", (job_id,)
    ).fetchone()
    # Force the job back to 'running' as if another worker were still actively driving it.
    db.execute("UPDATE regen_job SET status = 'running' WHERE id = ?", (job_id,))

    response = client.post(f"/workshop/jobs/{job_id}/item/{failed_item['id']}/retry")

    assert response.status_code == 409
    assert response.json()["detail"]["reason"] == "stale_or_superseded"
    item = db.execute("SELECT status FROM regen_job_item WHERE id = ?", (failed_item["id"],)).fetchone()
    assert item["status"] == "failed"  # never requeued


def test_retry_job_item_404_when_item_does_not_belong_to_url_job_id(client, monkeypatch):
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    e1 = entry_ids[0]

    async def fake_gen(envelope):
        if envelope.target_id == str(e1):
            raise RuntimeError("boom")
        yield "ok"

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(fake_gen, _fake_report_ok)
    )
    job_id = client.post("/workshop/apply-all").json()["job_id"]
    failed_item = db.execute(
        "SELECT id FROM regen_job_item WHERE job_id = ? AND status = 'failed'", (job_id,)
    ).fetchone()

    response = client.post(f"/workshop/jobs/{job_id + 999}/item/{failed_item['id']}/retry")

    assert response.status_code == 404
    assert response.json()["detail"]["reason"] == "item_job_mismatch"
    item = db.execute("SELECT status FROM regen_job_item WHERE id = ?", (failed_item["id"],)).fetchone()
    assert item["status"] == "failed"  # no-write; never requeued


def test_retry_job_item_409_request_format_changed_never_requeues(client, monkeypatch):
    """Acceptance 811-813: retry must REFUSE TO RUN (no requeue-then-fail-later) when the
    reconstructed request's fingerprint no longer matches what was stored at enqueue time."""
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    e1 = entry_ids[0]

    async def fake_gen(envelope):
        if envelope.target_id == str(e1):
            raise RuntimeError("boom")
        yield "ok"

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(fake_gen, _fake_report_ok)
    )
    job_id = client.post("/workshop/apply-all").json()["job_id"]
    failed_item = db.execute(
        "SELECT id FROM regen_job_item WHERE job_id = ? AND status = 'failed'", (job_id,)
    ).fetchone()
    db.execute(
        "UPDATE regen_job_item SET request_fingerprint = 'stale-fingerprint' WHERE id = ?",
        (failed_item["id"],),
    )

    response = client.post(f"/workshop/jobs/{job_id}/item/{failed_item['id']}/retry")

    assert response.status_code == 409
    assert response.json()["detail"]["reason"] == "request_format_changed"
    item = db.execute("SELECT status FROM regen_job_item WHERE id = ?", (failed_item["id"],)).fetchone()
    assert item["status"] == "failed"  # never requeued -- proves no requeue-then-fail-later


def test_retry_job_item_413_when_current_context_too_large_never_requeues(client, monkeypatch):
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    e1 = entry_ids[0]

    async def fake_gen(envelope):
        if envelope.target_id == str(e1):
            raise RuntimeError("boom")
        yield "ok"

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(fake_gen, _fake_report_ok)
    )
    job_id = client.post("/workshop/apply-all").json()["job_id"]
    failed_item = db.execute(
        "SELECT id FROM regen_job_item WHERE job_id = ? AND status = 'failed'", (job_id,)
    ).fetchone()

    async def _tiny_limit(model):
        return 1
    monkeypatch.setattr(llm_module, "get_model_max_prompt_tokens", _tiny_limit)

    response = client.post(f"/workshop/jobs/{job_id}/item/{failed_item['id']}/retry")

    assert response.status_code == 413
    assert response.json()["detail"]["reason"] == "context_too_large"
    item = db.execute("SELECT status FROM regen_job_item WHERE id = ?", (failed_item["id"],)).fetchone()
    assert item["status"] == "failed"  # never requeued


# ---------------------------------------------------------------------------
# Workstream 5 (Prompt Workshop Perspective controls): choose-stage rendering, typed contract
# validation, and server-side preset-key classification (never trusting the browser's claim).
# ---------------------------------------------------------------------------

def test_workshop_renders_choose_stage_with_all_perspective_radios(client):
    body = client.get("/workshop").text
    assert 'data-workshop-stage="choose"' in body
    for key in ("companion", "coach", "challenger", "analyst", "custom"):
        assert f'id="perspective-{key}"' in body
    assert 'name="perspective-choice"' in body
    assert 'id="perspective-data"' in body
    assert 'data-role="active-perspective"' in body


def test_workshop_choose_stage_prechecks_active_preset_key(client):
    """A fresh install seeds the Analyst preset active -- its radio must be pre-checked, and
    Custom must NOT be (plan requirement 9: derive initial selection from persisted preset_key)."""
    body = client.get("/workshop").text
    analyst_start = body.index('id="perspective-analyst"')
    analyst_tag = body[analyst_start:body.index(">", analyst_start)]
    assert "checked" in analyst_tag
    custom_start = body.index('id="perspective-custom"')
    custom_tag = body[custom_start:body.index(">", custom_start)]
    assert "checked" not in custom_tag


def test_workshop_choose_stage_defaults_to_custom_for_arbitrary_active_text(client):
    from unflincher.db import set_active_prompt

    db = client.app.state.db
    set_active_prompt(db, "my own custom instructions", "gpt-5.4")

    body = client.get("/workshop").text
    custom_start = body.index('id="perspective-custom"')
    custom_tag = body[custom_start:body.index(">", custom_start)]
    assert "checked" in custom_tag
    analyst_start = body.index('id="perspective-analyst"')
    analyst_tag = body[analyst_start:body.index(">", analyst_start)]
    assert "checked" not in analyst_tag


def test_apply_persists_preset_key_for_exact_preset_text(client):
    from unflincher.perspectives import get_preset

    coach = get_preset("coach")
    response = client.post("/workshop/apply", json={"draft_prompt": coach.prompt, "model": "test-model"})

    assert response.status_code == 200
    assert response.json()["preset_key"] == "coach"
    db = client.app.state.db
    active = db.execute("SELECT preset_key FROM persona_prompt WHERE is_active = 1").fetchone()
    assert active["preset_key"] == "coach"


def test_apply_persists_analyst_despite_forged_coach_hint_for_exact_analyst_text(client):
    from unflincher.perspectives import get_preset

    analyst = get_preset("analyst")
    response = client.post(
        "/workshop/apply",
        json={"draft_prompt": analyst.prompt, "model": "test-model", "preset_key": "coach"},
    )

    assert response.status_code == 200
    assert response.json()["preset_key"] == "analyst"
    db = client.app.state.db
    active = db.execute("SELECT preset_key FROM persona_prompt WHERE is_active = 1").fetchone()
    assert active["preset_key"] == "analyst"


def test_apply_persists_null_for_edited_preset_despite_matching_hint(client):
    from unflincher.perspectives import get_preset

    analyst = get_preset("analyst")
    edited = analyst.prompt + " (edited by the owner)"
    response = client.post(
        "/workshop/apply",
        json={"draft_prompt": edited, "model": "test-model", "preset_key": "analyst"},
    )

    assert response.status_code == 200
    assert response.json()["preset_key"] is None
    db = client.app.state.db
    active = db.execute("SELECT preset_key FROM persona_prompt WHERE is_active = 1").fetchone()
    assert active["preset_key"] is None


def test_apply_rejects_unknown_preset_key(client):
    db = client.app.state.db
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post(
        "/workshop/apply",
        json={"draft_prompt": "custom text", "model": "test-model", "preset_key": "nonexistent"},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "unknown_preset_key"
    after = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]
    assert after == before


def test_apply_rejects_empty_instructions(client):
    db = client.app.state.db
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post("/workshop/apply", json={"draft_prompt": "   ", "model": "test-model"})

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "empty_instructions"
    after = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]
    assert after == before


def test_apply_all_rejects_empty_instructions_and_writes_nothing(client):
    db = client.app.state.db
    _seed_entries(db)
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post("/workshop/apply-all", json={"draft_prompt": "\n\t ", "model": "test-model"})

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "empty_instructions"
    assert db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"] == before
    assert db.execute("SELECT COUNT(*) AS n FROM regen_job").fetchone()["n"] == 0


def test_apply_all_rejects_unknown_preset_key_and_writes_nothing(client):
    db = client.app.state.db
    _seed_entries(db)
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post(
        "/workshop/apply-all",
        json={"draft_prompt": "custom text", "model": "test-model", "preset_key": "forged"},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "unknown_preset_key"
    assert db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"] == before
    assert db.execute("SELECT COUNT(*) AS n FROM regen_job").fetchone()["n"] == 0


def test_apply_all_response_includes_resolved_preset_key_for_exact_preset(client, monkeypatch):
    from unflincher.perspectives import get_preset

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(_fake_gen_ok, _fake_report_ok)
    )
    db = client.app.state.db
    _seed_entries(db)
    challenger = get_preset("challenger")

    response = client.post(
        "/workshop/apply-all",
        json={"draft_prompt": challenger.prompt, "model": "test-model", "preset_key": "challenger"},
    )

    assert response.status_code == 200
    assert response.json()["preset_key"] == "challenger"
    active = db.execute("SELECT preset_key FROM persona_prompt WHERE is_active = 1").fetchone()
    assert active["preset_key"] == "challenger"


def test_apply_all_legacy_no_body_response_includes_existing_preset_key(client, monkeypatch):
    """The legacy no-body call regenerates under the ALREADY-active prompt -- its response must
    mirror whatever preset_key that prompt already has (fresh install: Analyst)."""
    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(_fake_gen_ok, _fake_report_ok)
    )
    db = client.app.state.db
    _seed_entries(db)

    response = client.post("/workshop/apply-all")

    assert response.status_code == 200
    assert response.json()["preset_key"] == "analyst"


def test_apply_all_busy_rollback_persists_no_prompt_or_preset_key(client):
    from unflincher.db import get_active_prompt

    db = client.app.state.db
    entry_ids = _seed_entries(db)
    original = db.execute(
        "SELECT id, preset_key FROM persona_prompt WHERE is_active = 1"
    ).fetchone()
    active_prompt = get_active_prompt(db)
    start_legacy_regen_job(db, active_prompt["id"], entry_ids)

    response = client.post(
        "/workshop/apply-all",
        json={"draft_prompt": "must roll back", "model": "test-model", "preset_key": "coach"},
    )

    assert response.status_code == 409
    active = db.execute("SELECT id, preset_key FROM persona_prompt WHERE is_active = 1").fetchone()
    assert dict(active) == dict(original)


def test_test_run_rejects_empty_instructions_before_lease(client):
    db = client.app.state.db
    entry_ids = _seed_entries(db)

    response = client.post(
        "/workshop/test-run", json={"draft_prompt": "   ", "entry_id": entry_ids[0]},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "empty_instructions"
    assert db.execute("SELECT COUNT(*) AS n FROM generation_lease").fetchone()["n"] == 0


def test_test_run_rejects_a_preset_key_field_before_route_execution(client, monkeypatch):
    """The approved contract says test-run accepts ONLY entry_id/draft_prompt/model. Sending a
    preset_key at all is a stable 422 raised by FastAPI's request validation, BEFORE the route
    body ever runs -- so no lease is acquired and nothing is written, exactly like any other
    malformed request."""
    def _boom(*args, **kwargs):
        raise AssertionError("the route must never execute for a rejected extra field")
    monkeypatch.setattr(llm_module, "stream_completion_envelope", _boom)
    db = client.app.state.db
    entry_ids = _seed_entries(db)
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post(
        "/workshop/test-run",
        json={"draft_prompt": "草稿", "entry_id": entry_ids[0], "preset_key": "coach"},
    )

    assert response.status_code == 422
    assert db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"] == before
    assert db.execute("SELECT COUNT(*) AS n FROM generation_lease").fetchone()["n"] == 0


def test_apply_rejects_an_unknown_extra_field_before_route_execution(client):
    db = client.app.state.db
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post(
        "/workshop/apply",
        json={"draft_prompt": "custom text", "model": "test-model", "bogus_field": "x"},
    )

    assert response.status_code == 422
    assert db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"] == before


def test_apply_all_rejects_an_unknown_extra_field_before_route_execution(client):
    db = client.app.state.db
    _seed_entries(db)
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post(
        "/workshop/apply-all",
        json={"draft_prompt": "custom text", "model": "test-model", "bogus_field": "x"},
    )

    assert response.status_code == 422
    assert db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"] == before
    assert db.execute("SELECT COUNT(*) AS n FROM regen_job").fetchone()["n"] == 0


class _FakeModelInfo:
    def __init__(self, id):
        self.id = id


def test_apply_400_for_unsupported_changed_model(client, monkeypatch):
    """Restores the REAL validate_selected_model (the autouse fixture fakes it to accept
    anything) so this test exercises the actual unsupported-id classification end to end."""
    monkeypatch.setattr(llm_module, "validate_selected_model", _real_validate_selected_model)

    async def _fake_infos():
        return [_FakeModelInfo("gpt-5.4")]
    monkeypatch.setattr(llm_module, "_list_model_infos", _fake_infos)

    db = client.app.state.db
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post(
        "/workshop/apply", json={"draft_prompt": "custom text", "model": "nonexistent-model"},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "unsupported_model"
    assert db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"] == before


def test_apply_503_when_changed_model_catalog_unavailable(client, monkeypatch):
    monkeypatch.setattr(llm_module, "validate_selected_model", _real_validate_selected_model)

    async def _broken_infos():
        raise RuntimeError("copilot CLI unreachable")
    monkeypatch.setattr(llm_module, "_list_model_infos", _broken_infos)

    db = client.app.state.db
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post(
        "/workshop/apply", json={"draft_prompt": "custom text", "model": "some-other-model"},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "model_limits_unavailable"
    assert db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"] == before


def test_apply_accepts_the_currently_active_model_despite_catalog_outage(client, monkeypatch):
    """The active model must never require a catalog round trip (plan requirement 7) -- posting
    Apply with the SAME model as the current active prompt must succeed even though the catalog
    is completely broken."""
    monkeypatch.setattr(llm_module, "validate_selected_model", _real_validate_selected_model)

    async def _broken_infos():
        raise RuntimeError("copilot CLI unreachable")
    monkeypatch.setattr(llm_module, "_list_model_infos", _broken_infos)

    db = client.app.state.db
    active_model = db.execute(
        "SELECT model FROM persona_prompt WHERE is_active = 1"
    ).fetchone()["model"]

    response = client.post(
        "/workshop/apply", json={"draft_prompt": "custom text", "model": active_model},
    )

    assert response.status_code == 200


def test_test_run_400_for_unsupported_changed_model(client, monkeypatch):
    monkeypatch.setattr(llm_module, "validate_selected_model", _real_validate_selected_model)

    async def _fake_infos():
        return [_FakeModelInfo("gpt-5.4")]
    monkeypatch.setattr(llm_module, "_list_model_infos", _fake_infos)

    db = client.app.state.db
    entry_ids = _seed_entries(db)

    response = client.post(
        "/workshop/test-run",
        json={"draft_prompt": "草稿", "entry_id": entry_ids[0], "model": "nonexistent-model"},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["reason"] == "unsupported_model"
    assert db.execute("SELECT COUNT(*) AS n FROM generation_lease").fetchone()["n"] == 0


def test_apply_all_503_when_changed_model_catalog_unavailable_writes_nothing(client, monkeypatch):
    monkeypatch.setattr(llm_module, "validate_selected_model", _real_validate_selected_model)

    async def _broken_infos():
        raise RuntimeError("copilot CLI unreachable")
    monkeypatch.setattr(llm_module, "_list_model_infos", _broken_infos)

    db = client.app.state.db
    _seed_entries(db)
    before = db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"]

    response = client.post(
        "/workshop/apply-all",
        json={"draft_prompt": "custom text", "model": "some-other-model"},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "model_limits_unavailable"
    assert db.execute("SELECT COUNT(*) AS n FROM persona_prompt").fetchone()["n"] == before
    assert db.execute("SELECT COUNT(*) AS n FROM regen_job").fetchone()["n"] == 0


def test_apply_all_legacy_no_body_returns_409_when_no_active_prompt_exists(client):
    """A compatible upgraded database may have zero persona_prompt rows (see the persistence
    workstream) -- the legacy no-body Apply-all path must not dereference None and 500; it must
    return a stable 409 telling the caller to Apply a prompt first, with no job/write."""
    db = client.app.state.db
    _seed_entries(db)
    db.execute("DELETE FROM persona_prompt")

    response = client.post("/workshop/apply-all")

    assert response.status_code == 409
    assert response.json()["detail"]["reason"] == "no_active_prompt"
    assert db.execute("SELECT COUNT(*) AS n FROM regen_job").fetchone()["n"] == 0


def test_apply_response_preset_key_reflects_the_actual_stored_row_not_a_recomputed_value(client, monkeypatch):
    """Regression: the response must read back the row db.py actually persisted (queried by
    new_id) rather than independently re-running classify_prompt() in the route -- proven here
    by counting calls to the real classify_prompt: exactly ONE call (db.py's own internal
    classification), never a second one from the route re-deriving the same value."""
    from unflincher.perspectives import classify_prompt as _real_classify_prompt
    from unflincher.perspectives import get_preset

    calls = []

    def _counting(prompt):
        calls.append(prompt)
        return _real_classify_prompt(prompt)
    monkeypatch.setattr("unflincher.perspectives.classify_prompt", _counting)

    coach = get_preset("coach")
    response = client.post("/workshop/apply", json={"draft_prompt": coach.prompt, "model": "test-model"})

    assert response.status_code == 200
    assert response.json()["preset_key"] == "coach"
    assert len(calls) == 1


def test_apply_all_response_preset_key_reflects_the_activated_row_not_a_recomputed_value(client, monkeypatch):
    from unflincher.perspectives import classify_prompt as _real_classify_prompt
    from unflincher.perspectives import get_preset

    monkeypatch.setattr(
        llm_module, "stream_completion_envelope", _dispatch_by_target(_fake_gen_ok, _fake_report_ok)
    )
    db = client.app.state.db
    _seed_entries(db)

    calls = []

    def _counting(prompt):
        calls.append(prompt)
        return _real_classify_prompt(prompt)
    monkeypatch.setattr("unflincher.perspectives.classify_prompt", _counting)

    challenger = get_preset("challenger")
    response = client.post(
        "/workshop/apply-all", json={"draft_prompt": challenger.prompt, "model": "test-model"},
    )

    assert response.status_code == 200
    assert response.json()["preset_key"] == "challenger"
    assert len(calls) == 1


def test_workshop_page_normalizes_an_unknown_stored_preset_key_to_custom(client):
    """A historical/removed preset key must never leave every radio unchecked -- it renders as
    Custom, and must NOT be reclassified by body text."""
    from unflincher.perspectives import get_preset

    db = client.app.state.db
    analyst = get_preset("analyst")
    db.execute(
        "UPDATE persona_prompt SET preset_key = 'retired-preset' WHERE is_active = 1 "
        "AND body_text = ?",
        (analyst.prompt,),
    )

    body = client.get("/workshop").text

    custom_start = body.index('id="perspective-custom"')
    custom_tag = body[custom_start:body.index(">", custom_start)]
    assert "checked" in custom_tag
    analyst_start = body.index('id="perspective-analyst"')
    analyst_tag = body[analyst_start:body.index(">", analyst_start)]
    assert "checked" not in analyst_tag
    # Never reclassified by body text despite the stored text being an exact Analyst match.
    assert "Active Perspective: Analyst" not in body


def test_workshop_page_always_selects_the_active_model_even_when_missing_from_catalog(client, monkeypatch):
    """If model discovery succeeds but omits the current active model, the page must still
    render and select it (using its own ID as display text) rather than silently defaulting the
    <select> to whatever the browser picks first."""
    from unflincher.db import set_active_prompt

    db = client.app.state.db
    set_active_prompt(db, "custom instructions", "orphaned-model")

    async def _fake_models():
        return [("gpt-5.5", "GPT-5.5"), ("claude-opus-4.8", "Claude Opus 4.8")]
    monkeypatch.setattr(llm_module, "list_available_models", _fake_models)

    body = client.get("/workshop").text

    assert 'value="orphaned-model"' in body
    option_start = body.index('value="orphaned-model"')
    option_tag = body[option_start:body.index("</option>", option_start) + len("</option>")]
    assert "selected" in option_tag
    assert ">orphaned-model<" in option_tag


@pytest.mark.parametrize("path, body", [
    ("/report/generate", None),
    ("/chat/message", {"message": "why"}),
    ("/entry/{entry}/commentary", None),
    ("/workshop/test-run", {"entry_id": "{entry}", "draft_prompt": "x"}),
    ("/workshop/apply-all", None),
])
def test_generating_with_a_retired_active_model_asks_for_another_one(client, monkeypatch, path, body):
    async def _catalog():
        return [SimpleNamespace(id="gpt-5.5", name="GPT-5.5")]

    monkeypatch.setattr(llm_module, "_list_model_infos", _catalog)
    monkeypatch.setattr(llm_module, "get_model_max_prompt_tokens", _real_model_limit)
    db = client.app.state.db
    _seed_entries(db)
    set_active_prompt(db, "x", "retired-model")
    entry_id = db.execute("SELECT id FROM diary_entry").fetchone()["id"]
    if body and "entry_id" in body:
        body = {**body, "entry_id": entry_id}

    response = client.post(path.format(entry=entry_id), json=body)

    assert response.status_code == 400
    assert response.json()["detail"] == {"reason": "unsupported_model", "model": "retired-model"}


def test_workshop_says_when_the_active_model_is_no_longer_offered(client, monkeypatch):
    async def _models():
        return [("gpt-5.5", "GPT-5.5")]

    monkeypatch.setattr(llm_module, "list_available_models", _models)
    db = client.app.state.db
    message = t("en", "app_js.unsupported_model")
    notice = re.compile(r'<[^>]*id="model-notice".*?</', re.S)

    def shown():
        return html.unescape(notice.search(client.get("/workshop").text)[0])

    set_active_prompt(db, "x", "retired-model")
    assert message in shown()
    set_active_prompt(db, "x", "gpt-5.5")
    assert message not in shown()
