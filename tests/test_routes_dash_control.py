"""Dashboard quiesce control plane: route authorization, quiesce idempotency, busy resume
refusal, and maintenance admission blocking across the existing generation entry points."""
import logging

import pytest
from fastapi.testclient import TestClient

import unflincher.llm as llm_module
from unflincher.app import create_app
from unflincher.auth import AccessJWTMiddleware
from unflincher.csrf import EXEMPT_PATHS as CSRF_EXEMPT_PATHS
from unflincher.db import (
    acquire_lease,
    entry_target_key,
    get_maintenance_locked,
    release_lease,
)
from unflincher.routes.dash_control import (
    DASH_CONTROL_PATHS,
    MAX_REPORTED_JOB_IDS,
    QUIESCE_PATH,
    RESUME_PATH,
    TOKEN_HEADER,
)

CONTROL_TOKEN = "fixture-dash-control-token-value"
AUTH = {TOKEN_HEADER: CONTROL_TOKEN}
STATUS_KEYS = {
    "locked",
    "idle",
    "active_lease_count",
    "running_regen_job_count",
    "running_regen_job_ids",
}


@pytest.fixture(autouse=True)
def _fake_model_limit(monkeypatch):
    """The entry-reflection and apply-all entry points preflight against the model catalog before
    they reach the maintenance gate. Fake the catalog so these tests never need a real Copilot
    client just to prove admission is blocked."""
    async def _fake_limit(model):
        return 200_000

    async def _accept_any_model(model, active_model):
        return None

    monkeypatch.setattr(llm_module, "get_model_max_prompt_tokens", _fake_limit)
    monkeypatch.setattr(llm_module, "validate_selected_model", _accept_any_model)


def _build_client(tmp_path, monkeypatch, *, token_file, require_access_auth="false"):
    monkeypatch.setenv("UNFLINCHER_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("UNFLINCHER_REQUIRE_ACCESS_AUTH", require_access_auth)
    if token_file is None:
        monkeypatch.delenv("UNFLINCHER_DASH_CONTROL_TOKEN_FILE", raising=False)
    else:
        monkeypatch.setenv("UNFLINCHER_DASH_CONTROL_TOKEN_FILE", str(token_file))

    async def _noop():
        pass

    monkeypatch.setattr(llm_module, "warm_up_client", _noop)
    monkeypatch.setattr(llm_module, "shutdown_client", _noop)
    return TestClient(create_app())


@pytest.fixture
def token_file(tmp_path):
    path = tmp_path / "dash-control-token"
    # Trailing newline on purpose: a file-based `podman secret create` usually keeps one.
    path.write_text(CONTROL_TOKEN + "\n", encoding="utf-8")
    return path


@pytest.fixture
def client(tmp_path, monkeypatch, token_file):
    """One application instance and one database connection for both roles: control calls carry
    the shared token header (AUTH), application calls carry the browser CSRF header."""
    with _build_client(tmp_path, monkeypatch, token_file=token_file) as test_client:
        test_client.get("/healthz")  # any GET response sets the csrf_token cookie
        test_client.headers.update({"X-CSRF-Token": test_client.cookies.get("csrf_token")})
        yield test_client


def _seed_entry(db) -> int:
    return db.execute(
        "INSERT INTO diary_entry (title, content_html_raw, content_html, content_text, "
        "entry_date, source) VALUES ('fixture entry', '<p>x</p>', '<p>x</p>', 'x', "
        "'2026-01-01', 'manual')"
    ).lastrowid


# ---------------------------------------------------------------------------
# Route authorization
# ---------------------------------------------------------------------------

def test_every_control_route_rejects_a_missing_token(client):
    for method, path in (("GET", QUIESCE_PATH), ("POST", QUIESCE_PATH), ("POST", RESUME_PATH)):
        response = client.request(method, path)
        assert response.status_code == 403, (method, path)
        assert response.json()["detail"] == {"reason": "dash_control_forbidden"}

    assert get_maintenance_locked(client.app.state.db) is False


def test_every_control_route_rejects_a_wrong_token(client):
    wrong = {TOKEN_HEADER: CONTROL_TOKEN + "x"}

    for method, path in (("GET", QUIESCE_PATH), ("POST", QUIESCE_PATH), ("POST", RESUME_PATH)):
        response = client.request(method, path, headers=wrong)
        assert response.status_code == 403, (method, path)
        assert response.json()["detail"] == {"reason": "dash_control_forbidden"}

    assert get_maintenance_locked(client.app.state.db) is False


def test_every_control_route_accepts_the_correct_token(client):
    assert client.get(QUIESCE_PATH, headers=AUTH).status_code == 200
    assert client.post(QUIESCE_PATH, headers=AUTH).status_code == 200
    assert client.post(RESUME_PATH, headers=AUTH).status_code == 200


def test_unconfigured_token_file_fails_closed(tmp_path, monkeypatch):
    with _build_client(tmp_path, monkeypatch, token_file=None) as bare:
        response = bare.get(QUIESCE_PATH, headers=AUTH)

        assert response.status_code == 403
        assert response.json()["detail"] == {"reason": "dash_control_forbidden"}


def test_unreadable_token_file_fails_closed(tmp_path, monkeypatch):
    with _build_client(tmp_path, monkeypatch, token_file=tmp_path / "never-created") as bare:
        response = bare.post(QUIESCE_PATH, headers=AUTH)

        assert response.status_code == 403
        assert get_maintenance_locked(bare.app.state.db) is False


def test_blank_token_file_fails_closed_and_never_matches_an_empty_header(tmp_path, monkeypatch):
    blank = tmp_path / "blank-token"
    blank.write_text("\n", encoding="utf-8")

    with _build_client(tmp_path, monkeypatch, token_file=blank) as bare:
        assert bare.post(QUIESCE_PATH, headers={TOKEN_HEADER: ""}).status_code == 403
        assert bare.post(QUIESCE_PATH, headers={TOKEN_HEADER: "anything"}).status_code == 403
        assert get_maintenance_locked(bare.app.state.db) is False


def test_oversized_token_file_fails_closed(tmp_path, monkeypatch):
    from unflincher.routes.dash_control import MAX_TOKEN_FILE_BYTES

    oversized = tmp_path / "oversized-token"
    oversized.write_text("z" * (MAX_TOKEN_FILE_BYTES + 1), encoding="utf-8")

    with _build_client(tmp_path, monkeypatch, token_file=oversized) as bare:
        assert bare.get(QUIESCE_PATH, headers={TOKEN_HEADER: "z" * 64}).status_code == 403


def test_a_rotated_token_file_takes_effect_on_the_next_request(client, token_file):
    rotated = "rotated-dash-control-token-value"
    token_file.write_text(rotated + "\n", encoding="utf-8")

    assert client.get(QUIESCE_PATH, headers=AUTH).status_code == 403
    assert client.get(QUIESCE_PATH, headers={TOKEN_HEADER: rotated}).status_code == 200


def test_the_control_token_is_never_logged(client, caplog):
    caplog.set_level(logging.DEBUG)

    client.get(QUIESCE_PATH, headers={TOKEN_HEADER: CONTROL_TOKEN + "-wrong"})
    client.post(QUIESCE_PATH, headers=AUTH)

    assert CONTROL_TOKEN not in caplog.text
    assert "denied" in caplog.text


def test_a_public_request_without_the_token_stays_denied_while_access_auth_is_required(
    tmp_path, monkeypatch, token_file
):
    """The Cloudflare Access bypass covers exactly these paths and grants nothing on its own: an
    unauthenticated public request is still refused by the route's own token check, while a
    normal application path keeps failing at the Access layer."""
    with _build_client(
        tmp_path, monkeypatch, token_file=token_file, require_access_auth="true"
    ) as edge:
        for method, path in (
            ("GET", QUIESCE_PATH),
            ("POST", QUIESCE_PATH),
            ("POST", RESUME_PATH),
        ):
            anonymous = edge.request(method, path)
            assert anonymous.status_code == 403, (method, path)
            assert anonymous.json()["detail"] == {"reason": "dash_control_forbidden"}

        application_path = edge.get("/")
        assert application_path.status_code == 403
        assert application_path.json()["detail"] == "missing Cloudflare Access token"

        assert edge.get(QUIESCE_PATH, headers=AUTH).status_code == 200
        assert get_maintenance_locked(edge.app.state.db) is False


def test_only_the_two_control_paths_are_exempted():
    assert set(DASH_CONTROL_PATHS) == {
        "/internal/dash-control/quiesce",
        "/internal/dash-control/resume",
    }
    assert AccessJWTMiddleware.EXEMPT_PATHS == {
        "/healthz",
        "/robots.txt",
        "/internal/dash-control/quiesce",
        "/internal/dash-control/resume",
    }
    assert set(CSRF_EXEMPT_PATHS) == set(DASH_CONTROL_PATHS)


def test_control_posts_need_no_csrf_cookie_while_application_posts_still_do(
    tmp_path, monkeypatch, token_file
):
    with _build_client(tmp_path, monkeypatch, token_file=token_file) as machine:
        assert "csrf_token" not in machine.cookies

        assert machine.post(QUIESCE_PATH, headers=AUTH).status_code == 200
        assert machine.post(RESUME_PATH, headers=AUTH).status_code == 200
        assert "csrf_token" not in machine.cookies

        refused = machine.post("/workshop/language", json={"lang": "en"})
        assert refused.status_code == 403
        assert refused.json()["detail"] == "missing or invalid CSRF token"


# ---------------------------------------------------------------------------
# Quiesce, status, and resume semantics
# ---------------------------------------------------------------------------

def test_status_returns_a_bounded_object_on_a_running_service(client):
    body = client.get(QUIESCE_PATH, headers=AUTH).json()

    assert set(body) == STATUS_KEYS
    assert body == {
        "locked": False,
        "idle": False,
        "active_lease_count": 0,
        "running_regen_job_count": 0,
        "running_regen_job_ids": [],
    }


def test_quiesce_is_idempotent(client):
    db = client.app.state.db

    first = client.post(QUIESCE_PATH, headers=AUTH)
    second = client.post(QUIESCE_PATH, headers=AUTH)

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert set(first.json()) == STATUS_KEYS
    assert first.json()["locked"] is True
    assert first.json()["idle"] is True
    assert get_maintenance_locked(db) is True


def test_status_reports_not_idle_until_an_active_lease_drains(client):
    db = client.app.state.db
    lease_id = acquire_lease(db, entry_target_key(7), "direct", "owner-a")

    quiesced = client.post(QUIESCE_PATH, headers=AUTH).json()

    assert quiesced["locked"] is True
    assert quiesced["idle"] is False
    assert quiesced["active_lease_count"] == 1
    assert quiesced["running_regen_job_ids"] == []

    release_lease(db, lease_id)
    drained = client.get(QUIESCE_PATH, headers=AUTH).json()

    assert drained["idle"] is True
    assert drained["active_lease_count"] == 0


def test_status_reports_not_idle_while_the_gate_is_open(client):
    db = client.app.state.db
    acquire_lease(db, entry_target_key(7), "direct", "owner-a")

    body = client.get(QUIESCE_PATH, headers=AUTH).json()

    assert body["locked"] is False
    assert body["idle"] is False
    assert body["active_lease_count"] == 1


def test_status_stays_bounded_when_many_jobs_run(client, monkeypatch):
    from unflincher.routes import dash_control

    monkeypatch.setattr(
        dash_control,
        "get_generation_activity",
        lambda db: {"active_lease_count": 0, "running_regen_job_ids": list(range(1, 100))},
    )

    body = client.get(QUIESCE_PATH, headers=AUTH).json()

    assert body["running_regen_job_count"] == 99
    assert len(body["running_regen_job_ids"]) == MAX_REPORTED_JOB_IDS


def test_resume_refuses_while_a_lease_is_active_and_keeps_the_gate_closed(client):
    db = client.app.state.db
    lease_id = acquire_lease(db, entry_target_key(7), "direct", "owner-a")
    client.post(QUIESCE_PATH, headers=AUTH)

    refused = client.post(RESUME_PATH, headers=AUTH)

    assert refused.status_code == 409
    assert refused.json()["detail"] == {
        "reason": "generation_active",
        "locked": True,
        "idle": False,
        "active_lease_count": 1,
        "running_regen_job_count": 0,
        "running_regen_job_ids": [],
    }
    assert get_maintenance_locked(db) is True

    release_lease(db, lease_id)
    resumed = client.post(RESUME_PATH, headers=AUTH)

    assert resumed.status_code == 200
    assert resumed.json()["locked"] is False
    assert get_maintenance_locked(db) is False


def test_resume_refuses_while_a_regeneration_job_is_running(client):
    db = client.app.state.db
    prompt_id = db.execute("SELECT id FROM persona_prompt ORDER BY id LIMIT 1").fetchone()["id"]
    job_id = db.execute(
        "INSERT INTO regen_job (prompt_version_id, status) VALUES (?, 'running')", (prompt_id,)
    ).lastrowid
    client.post(QUIESCE_PATH, headers=AUTH)

    refused = client.post(RESUME_PATH, headers=AUTH)

    assert refused.status_code == 409
    assert refused.json()["detail"]["reason"] == "generation_active"
    assert refused.json()["detail"]["running_regen_job_ids"] == [job_id]
    assert refused.json()["detail"]["running_regen_job_count"] == 1
    assert get_maintenance_locked(db) is True

    db.execute("UPDATE regen_job SET status = 'done' WHERE id = ?", (job_id,))

    assert client.post(RESUME_PATH, headers=AUTH).status_code == 200
    assert get_maintenance_locked(db) is False


def test_resume_is_idempotent(client):
    db = client.app.state.db
    client.post(QUIESCE_PATH, headers=AUTH)

    responses = [client.post(RESUME_PATH, headers=AUTH) for _ in range(3)]

    assert [response.status_code for response in responses] == [200, 200, 200]
    assert responses[0].json() == responses[1].json() == responses[2].json()
    assert responses[0].json()["locked"] is False
    assert get_maintenance_locked(db) is False


def test_resume_stays_idempotent_after_generation_starts_again(client):
    """A repeated or retried resume must not be turned into a conflict by leases that were
    legitimately acquired after the gate was already open."""
    db = client.app.state.db
    client.post(QUIESCE_PATH, headers=AUTH)
    assert client.post(RESUME_PATH, headers=AUTH).status_code == 200

    acquire_lease(db, entry_target_key(7), "direct", "owner-a")
    repeated = client.post(RESUME_PATH, headers=AUTH)

    assert repeated.status_code == 200
    assert repeated.json()["locked"] is False
    assert repeated.json()["active_lease_count"] == 1


# ---------------------------------------------------------------------------
# Admission blocking across the existing generation entry points
# ---------------------------------------------------------------------------

def test_quiesce_blocks_every_generation_entry_point(client):
    """One quiesce through the control plane blocks admission on every route that starts new
    generation work, through the same maintenance gate the CLI maintenance command uses. No
    lease and no job is written on any of these refusals."""
    db = client.app.state.db
    entry_id = _seed_entry(db)

    assert client.post(QUIESCE_PATH, headers=AUTH).json()["locked"] is True

    refusals = {
        "entry commentary": client.post(f"/entry/{entry_id}/commentary"),
        "entry conversation": client.post(f"/entry/{entry_id}/chat", json={"message": "hello"}),
        "life report": client.post("/report/generate"),
        "general conversation": client.post("/chat/message", json={"message": "hello"}),
        "workshop preview": client.post(
            "/workshop/test-run", json={"draft_prompt": "draft", "entry_id": entry_id}
        ),
        "workshop apply all": client.post("/workshop/apply-all"),
    }

    for label, response in refusals.items():
        assert response.status_code == 503, label
        assert response.json()["detail"]["reason"] == "maintenance_locked", label

    assert db.execute("SELECT COUNT(*) AS n FROM generation_lease").fetchone()["n"] == 0
    assert db.execute("SELECT COUNT(*) AS n FROM regen_job").fetchone()["n"] == 0


def test_resume_readmits_generation(client):
    db = client.app.state.db
    entry_id = _seed_entry(db)
    client.post(QUIESCE_PATH, headers=AUTH)
    assert client.post(f"/entry/{entry_id}/commentary").status_code == 503

    assert client.post(RESUME_PATH, headers=AUTH).status_code == 200

    # Admission is open again: the same gate that refused above now grants a lease.
    lease_id = acquire_lease(db, entry_target_key(entry_id), "direct", "owner-a")
    assert lease_id is not None
    release_lease(db, lease_id)
