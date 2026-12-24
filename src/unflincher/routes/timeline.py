from datetime import date

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from unflincher.db import (
    get_entries_with_active_commentary_job,
    get_entry_year_counts,
    get_ordered_entry_ids,
    get_reflected_entry_ids,
    search_entries,
)
from unflincher.onboarding import ACTIVE, IMPORT_DOCS_URL, get_onboarding_state
from unflincher.templates_env import templates
from unflincher.text_metrics import count_writing_units, entry_label
from unflincher.wellbeing import list_scores

router = APIRouter()

_FINDER_LIMIT = 60
_SNIPPET_CHARACTERS = 90
_STRIP_SLOTS = 26
_STRIP_HEIGHT = 18


def build_year_strip(db, current_date: str) -> list[dict]:
    """Oldest year first: how many entries fall in each two-week slot, as SVG bar attributes."""
    rows = db.execute("SELECT substr(entry_date, 1, 10) AS day FROM diary_entry").fetchall()
    slots: dict[int, list[int]] = {}
    for row in rows:
        day = date.fromisoformat(row["day"])
        year = slots.setdefault(day.year, [0] * _STRIP_SLOTS)
        year[min((day.timetuple().tm_yday - 1) // 14, _STRIP_SLOTS - 1)] += 1
    busiest = max((max(year) for year in slots.values()), default=1)
    return [
        {
            "year": year,
            "count": sum(counts),
            "is_current": str(year) == current_date[:4],
            "bars": [
                {"x": index * 4, "y": _STRIP_HEIGHT - height, "height": height}
                for index, count in enumerate(counts)
                for height in [2 + round(count / busiest * (_STRIP_HEIGHT - 2))]
            ],
        }
        for year, counts in sorted(slots.items())
    ]


def _snippet(text: str, query: str) -> str:
    flat = " ".join(text.split())
    found = flat.lower().find(query.lower()) if query else 0
    start = max(0, found - 20)
    snippet = flat[start:start + _SNIPPET_CHARACTERS]
    return f"…{snippet}" if start else snippet


def _render_archive(request: Request, query: str = ""):
    db = request.app.state.db
    active_job_entry_ids = get_entries_with_active_commentary_job(db)
    reflected_entry_ids = get_reflected_entry_ids(db)
    entries = [
        {
            "id": row["id"], "title": entry_label(row), "entry_date": row["entry_date"],
            "year": row["entry_date"][:4], "has_commentary": row["id"] in reflected_entry_ids,
            "is_generating": row["id"] in active_job_entry_ids,
            "word_count": count_writing_units(row["content_text"]),
        }
        for row in search_entries(db, query)
    ]
    # Lightweight, data-derived onboarding (see onboarding.py's module docstring and the plan's
    # Lightweight onboarding section) -- no wizard, cookie, or persisted flag; get_onboarding_state
    # is the ONE place that reads existing DB rows and decides what the archive should show.
    onboarding_state = get_onboarding_state(db)
    return templates.TemplateResponse(request, "timeline.html", {
        "entries": entries,
        "query": query,
        "years": get_entry_year_counts(db) if onboarding_state.entry_count and not query else [],
        "entry_count": len(entries),
        "archive_is_empty": onboarding_state.entry_count == 0,
        "show_onboarding_panel": onboarding_state.show_start_panel and not query,
        "import_docs_url": IMPORT_DOCS_URL,
    })


@router.get("/")
async def home(request: Request):
    """Opens the newest entry. Until something has been generated there is nothing to read beside an
    entry, so a new archive gets its first steps here instead."""
    db = request.app.state.db
    if get_onboarding_state(db).stage != ACTIVE:
        return _render_archive(request)
    return RedirectResponse(f"/entry/{get_ordered_entry_ids(db)[-1]}", status_code=302)


@router.get("/archive")
async def archive(request: Request, q: str = ""):
    return _render_archive(request, q.strip())


@router.get("/archive/days")
async def archive_days(request: Request):
    """Every entry as one bar of the year strip (see static/js/strip.js), oldest first."""
    db = request.app.state.db
    scores = {point.entry_id: point.score for point in list_scores(db, {})}
    return [
        {
            "id": row["id"], "day": row["entry_date"][:10], "title": entry_label(row),
            "words": count_writing_units(row["content_text"]), "score": scores.get(row["id"]),
        }
        for row in reversed(search_entries(db, ""))
    ]


@router.get("/archive/search")
async def archive_search(request: Request, q: str = ""):
    """The finder dialog's result list (see partials/finder.html)."""
    query = q.strip()
    rows = search_entries(request.app.state.db, query, limit=_FINDER_LIMIT + 1)
    return templates.TemplateResponse(request, "partials/finder_results.html", {
        "query": query,
        "has_more": len(rows) > _FINDER_LIMIT,
        "results": [
            {
                "id": row["id"], "title": entry_label(row), "entry_date": row["entry_date"],
                "year": row["entry_date"][:4], "snippet": _snippet(row["content_text"], query),
            }
            for row in rows[:_FINDER_LIMIT]
        ],
    })
