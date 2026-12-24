"""Generations whose result is stored: the Life Report and both Conversation surfaces.

They run as server-side tasks. The browser that asked only follows along, so closing the tab, a
sleeping phone, or a dropped connection never loses a reply that was already paid for. The target's
lease marks the generation as running; pages opened meanwhile poll generation_status() below. The
Prompt Workshop preview stores nothing and therefore stays bound to its request (see routes/sse.py)."""
import asyncio
import contextlib
import json
import logging
import sqlite3
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import Response
from sse_starlette.sse import EventSourceResponse

from unflincher import llm
from unflincher.db import get_lease_by_target, release_lease
from unflincher.i18n import t
from unflincher.templates_env import get_current_language, templates

logger = logging.getLogger(__name__)

router = APIRouter()

# Reason codes sent in the `error` event, with the message shown to a reader who returns later.
# app.js maps the same codes for a reader who is watching (see stableErrorNoticeMessage).
_REASON_MESSAGE_KEYS = {
    "interrupted": "app_js.stream_interrupted",
    "model_rate_limited": "app_js.model_rate_limited",
    "model_auth_failed": "app_js.model_auth_failed",
    "reply_incomplete": "app_js.reply_incomplete",
}


def failure_reason(exc: Exception) -> str:
    if isinstance(exc, llm.IncompleteCompletionError):
        return "reply_incomplete"
    if isinstance(exc, llm.ModelSessionError):
        if exc.error_type in ("rate_limit", "quota") or exc.status_code == 429:
            return "model_rate_limited"
        if exc.error_type in ("authentication", "authorization") or exc.status_code in (401, 403):
            return "model_auth_failed"
    return "interrupted"


@dataclass(frozen=True)
class GenerationFailure:
    reason: str
    at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class GenerationHub:
    """Owns the running generation tasks of one app instance."""

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task] = set()
        # Why the last generation of a target failed, for readers who were not watching. Lost on
        # restart, when the page falls back to the generic message.
        self._failures: dict[str, GenerationFailure] = {}

    def start(
        self, db: sqlite3.Connection, *, target_key: str, lease_id: int, body: AsyncIterator[dict],
    ) -> EventSourceResponse:
        """Run `body` to its end whether or not the returned response is ever read, then release the
        lease. `body` stores its result and yields SSE events, the last one being `done`."""
        self._failures.pop(target_key, None)
        events: asyncio.Queue[dict | None] = asyncio.Queue()
        task = asyncio.create_task(self._run(db, target_key, lease_id, body, events))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

        async def follow() -> AsyncIterator[dict]:
            while (event := await events.get()) is not None:
                yield event

        return EventSourceResponse(
            follow(), sep="\n", headers={"X-Generation-Status": status_url(target_key)}
        )

    async def _run(self, db, target_key, lease_id, body, events) -> None:
        # The browser reloads on the final event, so it is sent only once the lease is gone.
        # Otherwise the reloaded page would claim that the reply is still being written.
        final = None
        try:
            async for event in body:
                if event["event"] == "done":
                    final = event
                else:
                    events.put_nowait(event)
        except Exception as exc:
            logger.exception("generation failed for %s", target_key)
            failure = self._failures[target_key] = GenerationFailure(failure_reason(exc))
            final = {"event": "error", "data": json.dumps({"reason": failure.reason})}
        finally:
            release_lease(db, lease_id)
            if final is not None:
                events.put_nowait(final)
            events.put_nowait(None)

    def failure(self, target_key: str) -> GenerationFailure | None:
        return self._failures.get(target_key)

    async def shutdown(self) -> None:
        """Cancel what is still running, before the database and the Copilot client go away."""
        for task in (tasks := list(self._tasks)):
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task


async def relay_tokens(prepared: llm.PreparedRequest, chunks: list[str]) -> AsyncIterator[dict]:
    """The SSE events for one model answer. When it ends, `chunks` holds exactly the final text."""
    async for token in llm.generate_from_prepared(prepared):
        if isinstance(token, llm.StreamRestarted):
            chunks[:] = [token.text]
            yield {"event": "restart", "data": json.dumps({"text": token.text}, ensure_ascii=False)}
        else:
            chunks.append(token)
            yield {"event": "token", "data": token}


def status_url(target_key: str) -> str:
    return f"/generation-status/{target_key}"


def generation_context(request: Request, target_key: str) -> dict:
    """What a page needs to show about its target's generation: the URL to poll while one runs, and
    the reason if the last one failed."""
    if get_lease_by_target(request.app.state.db, target_key) is not None:
        return {"generation_status_url": status_url(target_key), "generation_failure": None}
    failure = request.app.state.generations.failure(target_key)
    key = _REASON_MESSAGE_KEYS[failure.reason if failure else "interrupted"]
    return {
        "generation_status_url": None,
        "generation_failure": t(get_current_language(request), key),
    }


@router.get("/generation-status/{target_key}")
async def generation_status(request: Request, target_key: str):
    """Polled by partials/generation_status.html, and by app.js after a dropped connection. Answers
    204 with HX-Refresh once the target is idle, which makes htmx load the finished page."""
    if get_lease_by_target(request.app.state.db, target_key) is None:
        return Response(status_code=204, headers={"HX-Refresh": "true"})
    return templates.TemplateResponse(
        request, "partials/generation_status.html",
        {"generation_status_url": status_url(target_key)},
    )
