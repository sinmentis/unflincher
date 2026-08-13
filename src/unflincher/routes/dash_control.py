"""Dashboard quiesce control plane: the three machine-to-machine endpoints the dashboard
controller calls to stop admitting new generation work, watch the existing work drain, and open
the application again.

Authorization is route-level and mandatory. Every request must carry X-Dash-Control-Token, and
the presented value is compared with secrets.compare_digest against the token read from the file
named by UNFLINCHER_DASH_CONTROL_TOKEN_FILE (a mounted Podman secret in production, see
deploy/quadlet/unflincher.container). An unconfigured, unreadable, oversized, or empty token file
denies every request: this control plane fails closed and is simply unreachable until the
operator provisions the secret. The token value is never logged, never echoed in a response, and
never read from an environment variable.

These are the only paths exempt from the Cloudflare Access check (see auth.py) and from the
browser CSRF check (see csrf.py). The exemption is safe ONLY because the token check above is
unconditional for all three paths: the dashboard controller is a local machine client with no
Access identity and no browser cookie, so the shared token IS this control plane's authentication.

No maintenance or batch state machinery lives here. The routes reuse db.py's existing seams
(set_maintenance_locked, get_generation_activity, unlock_maintenance_if_idle), so quiesce control
enforces exactly the same admission and drain semantics as the CLI maintenance command."""
import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request

from unflincher.db import (
    GenerationActivityError,
    get_generation_activity,
    get_maintenance_locked,
    set_maintenance_locked,
    unlock_maintenance_if_idle,
)

logger = logging.getLogger(__name__)

PREFIX = "/internal/dash-control"
QUIESCE_PATH = f"{PREFIX}/quiesce"
RESUME_PATH = f"{PREFIX}/resume"
# The pause and status operations share one path and differ by method (POST pauses, GET reports),
# so the exempt set holds two distinct paths for three operations.
DASH_CONTROL_PATHS = frozenset({QUIESCE_PATH, RESUME_PATH})

TOKEN_HEADER = "X-Dash-Control-Token"
# A control token is a short secret; anything larger is a misconfigured mount, not a token.
MAX_TOKEN_FILE_BYTES = 4096
# The status object stays bounded: a caller polling a stuck drain must never be handed an
# unbounded list. running_regen_job_count always reports the true total.
MAX_REPORTED_JOB_IDS = 32


def _load_control_token(token_file: str) -> str | None:
    """Return the configured control token, or None when this control plane is not usable.

    Read per request so an operator can rotate the mounted secret without restarting the
    application. Every failure mode (no path configured, missing or unreadable file, oversized
    file, undecodable bytes, blank content) returns None and therefore denies the request."""
    if not token_file:
        return None
    try:
        with open(token_file, "rb") as handle:
            raw = handle.read(MAX_TOKEN_FILE_BYTES + 1)
    except OSError:
        return None
    if len(raw) > MAX_TOKEN_FILE_BYTES:
        return None
    try:
        token = raw.decode("utf-8").strip()
    except UnicodeDecodeError:
        return None
    return token or None


def require_dash_control_token(request: Request) -> None:
    """Mandatory authorization for every dash-control route. Denials are logged without the
    presented or expected token value and always use one indistinguishable 403, so an
    unauthenticated caller cannot tell a wrong token from an unprovisioned deployment."""
    expected = _load_control_token(request.app.state.settings.dash_control_token_file)
    if expected is None:
        logger.warning(
            "dash control request denied: control token is unconfigured or unreadable"
        )
        raise HTTPException(status_code=403, detail={"reason": "dash_control_forbidden"})

    presented = request.headers.get(TOKEN_HEADER)
    # Header values arrive latin-1 decoded, so encoding back with latin-1 recovers the exact
    # bytes the caller sent and compares them with the file's exact bytes.
    if presented is None or not secrets.compare_digest(
        presented.encode("latin-1", "replace"), expected.encode("utf-8")
    ):
        logger.warning("dash control request denied: missing or invalid control token")
        raise HTTPException(status_code=403, detail={"reason": "dash_control_forbidden"})


router = APIRouter(prefix=PREFIX, dependencies=[Depends(require_dash_control_token)])


def _status_payload(db) -> dict[str, object]:
    """The bounded, non-private drain state the controller polls. `idle` is the single condition
    the controller waits for before stopping the process: the gate is closed AND every admitted
    generation lease and regeneration job has drained."""
    locked = get_maintenance_locked(db)
    activity = get_generation_activity(db)
    running_job_ids = list(activity["running_regen_job_ids"])
    active_lease_count = int(activity["active_lease_count"])
    return {
        "locked": locked,
        "idle": locked and not running_job_ids and active_lease_count == 0,
        "active_lease_count": active_lease_count,
        "running_regen_job_count": len(running_job_ids),
        "running_regen_job_ids": running_job_ids[:MAX_REPORTED_JOB_IDS],
    }


@router.post("/quiesce")
async def quiesce(request: Request):
    """Close the maintenance gate so no NEW generation work is admitted, and report the current
    drain state. Idempotent: setting an already-closed gate is a no-op write that returns the
    same 200 status object. Work admitted before the gate closed keeps running on purpose, so
    `idle` is often false in this response; the controller polls GET until it turns true."""
    db = request.app.state.db
    set_maintenance_locked(db, True)
    return _status_payload(db)


@router.get("/quiesce")
async def quiesce_status(request: Request):
    """Report the drain state without changing it."""
    return _status_payload(request.app.state.db)


@router.post("/resume")
async def resume(request: Request):
    """Open the gate again through db.unlock_maintenance_if_idle, the atomic seam that verifies
    the drain state and clears the flag under one writer lock. Refuses with 409 while admitted
    work is still active, leaving the gate closed. Idempotent: resuming an already-open gate
    returns 200 without touching the flag, so a repeated or retried resume can never be turned
    into a spurious conflict by generation that legitimately started after the first resume."""
    db = request.app.state.db
    if not get_maintenance_locked(db):
        return _status_payload(db)
    try:
        unlock_maintenance_if_idle(db)
    except GenerationActivityError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "reason": "generation_active",
                "locked": True,
                "idle": False,
                "active_lease_count": exc.active_lease_count,
                "running_regen_job_count": len(exc.running_regen_job_ids),
                "running_regen_job_ids": exc.running_regen_job_ids[:MAX_REPORTED_JOB_IDS],
            },
        ) from exc
    return _status_payload(db)
