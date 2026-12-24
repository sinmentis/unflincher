from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from unflincher.db import get_distinct_entry_days
from unflincher.sanitize import plain_text_to_safe_html
from unflincher.templates_env import templates

router = APIRouter()


class NewEntryRequest(BaseModel):
    title: str = ""
    content: str
    entry_date: str | None = None
    # The browser's own timestamp with its UTC offset. Absent from a stale cached page.
    written_at: str | None = None


def _parse_written_at(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        parsed = None
    if parsed is None or parsed.tzinfo is None:
        raise HTTPException(
            status_code=400, detail="written_at must be an ISO 8601 timestamp with an offset"
        )
    return parsed


def _recency_context(db) -> dict:
    """Builds the New Entry page's quiet context line. This diary is used sporadically (not
    daily), so a naive streak counter would show 0 or 1 nearly always and read as broken. Only
    surface a streak once it reaches 2+ days; otherwise fall back to "last entry N days ago"
    (always meaningful regardless of cadence); a brand new diary with no entries yet shows
    nothing at all."""
    days = get_distinct_entry_days(db)
    if not days:
        return {}
    latest = date.fromisoformat(days[0])
    # Entry dates are the owner's local dates and this clock is UTC, so ahead of UTC the newest entry
    # can be dated "tomorrow". Treat it as today rather than counting backwards.
    today = max(datetime.now(timezone.utc).date(), latest)
    day_set = {date.fromisoformat(d) for d in days}
    streak = 0
    # Yesterday still counts: a streak is not broken until a full day passes without writing.
    cursor = latest if (today - latest).days <= 1 else today
    while cursor in day_set:
        streak += 1
        cursor -= timedelta(days=1)
    if streak >= 2:
        return {"streak_days": streak}
    days_since_last = (today - latest).days
    return {"days_since_last": days_since_last}


@router.get("/new")
async def new_entry_form(request: Request):
    db = request.app.state.db
    return templates.TemplateResponse(request, "new_entry.html", _recency_context(db))


@router.post("/new")
async def create_new_entry(request: Request, body: NewEntryRequest):
    db = request.app.state.db
    if not body.content.strip():
        raise HTTPException(status_code=400, detail={"reason": "empty_content"})
    now = datetime.now(timezone.utc)
    # The archive's canonical order compares entry_date text, which starts with local wall-clock
    # time. Joining a local date to UTC time of day would reverse two entries written on one day.
    written_at = _parse_written_at(body.written_at) if body.written_at else now

    picked_date_str = body.entry_date
    if picked_date_str:
        try:
            picked_date = date.fromisoformat(picked_date_str)
        except ValueError:
            raise HTTPException(status_code=400, detail="entry_date must be YYYY-MM-DD")
        # The browser's date picker defaults/caps at LOCAL "today" (by design -- see the spec),
        # but this check runs against the server's UTC date. For any positive-UTC-offset
        # timezone (this app's owner is UTC+12), local "today" is genuinely one calendar day
        # ahead of UTC "today" for roughly half of every day -- rejecting that would reject the
        # picker's own default value. A one-day grace window keeps this a backstop against
        # clearly-bogus future dates (anything more than a day ahead) without fighting the
        # picker's legitimate default.
        if picked_date > now.date() + timedelta(days=1):
            raise HTTPException(status_code=400, detail="entry_date cannot be in the future")
        # Combine the picked DATE with the time of day it was written, so entry_date
        # keeps the exact full-ISO-8601-with-offset format every other row already uses (a bare
        # YYYY-MM-DD would sort lexicographically BEFORE a same-day full timestamp, corrupting
        # same-day ordering relative to other rows -- see the plan's Global Constraints).
        entry_date = datetime.combine(
            picked_date, written_at.time(), written_at.tzinfo
        ).isoformat(timespec="seconds")
    else:
        # Backward compatibility: no entry_date field at all (e.g. a stale cached page from
        # before this change) behaves exactly as it always has.
        entry_date = written_at.isoformat()

    safe_html = plain_text_to_safe_html(body.content)
    cur = db.execute(
        "INSERT INTO diary_entry (title, content_html_raw, content_html, content_text, "
        "entry_date, source) VALUES (?, ?, ?, ?, ?, 'manual')",
        (body.title, body.content, safe_html, body.content, entry_date),
    )
    return JSONResponse({"entry_id": cur.lastrowid})
