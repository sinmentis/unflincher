"""Matches the phrases a reflection, report, or reply puts in quotation marks to the journal
entries they came from. A quotation is linked only when an entry contains it word for word, so a
paraphrase or an invented quote simply stays plain text."""
import re
from dataclasses import dataclass

from unflincher.text_metrics import contains_cjk, count_writing_units, entry_label

# One alternative per quotation style used by the nine interface languages.
_QUOTED_RE = re.compile(
    "“([^“”\n]+)”"
    "|„([^„“”\n]+)[“”]"
    "|«([^«»\n]+)»"
    "|「([^「」\n]+)」"
    "|『([^『』\n]+)』"
    '|"([^"\n]+)"'
)
_EDGE_PUNCTUATION = " \t\u00a0\u202f.,;:!?…。，、；：！？*_"


@dataclass(frozen=True)
class QuoteLink:
    text: str
    entry_id: int
    entry_date: str
    title: str


def extract_quotes(text: str) -> list[str]:
    """Every distinct quoted phrase long enough to identify a passage, in reading order."""
    quotes: list[str] = []
    for match in _QUOTED_RE.finditer(text):
        quote = next(group for group in match.groups() if group is not None).strip(_EDGE_PUNCTUATION)
        # A single word in quotation marks is usually emphasis, not evidence.
        if count_writing_units(quote) < (3 if contains_cjk(quote) else 2):
            continue
        if quote not in quotes:
            quotes.append(quote)
    return quotes


def link_quotes(text: str, entries: list, *, prefer_id: int | None = None) -> list[QuoteLink]:
    """`entries` rows need id, entry_date, content_text, and a display `label`. When several entries
    contain a phrase, the preferred entry wins, then one whose date the text names, then the oldest."""
    links = []
    for quote in extract_quotes(text):
        matches = [entry for entry in entries if quote in entry["content_text"]]
        if not matches:
            continue
        best = min(
            matches,
            key=lambda entry: (
                entry["id"] != prefer_id,
                entry["entry_date"][:10] not in text,
                entry["entry_date"],
                entry["id"],
            ),
        )
        links.append(QuoteLink(quote, best["id"], best["entry_date"][:10], best["label"]))
    return links


def as_json(links: list[QuoteLink]) -> list[dict]:
    """The shape static/js/evidence.js reads from the page's #quote-links block."""
    return [
        {
            "text": link.text, "entry": link.entry_id,
            "date": link.entry_date[:7].replace("-", "."),
        }
        for link in links
    ]


def load_quotable_entries(conn) -> list[dict]:
    """The whole archive in canonical order, in the row shape link_quotes reads."""
    rows = conn.execute(
        "SELECT id, title, entry_date, content_text FROM diary_entry ORDER BY entry_date ASC, id ASC"
    ).fetchall()
    return [{**dict(row), "label": entry_label(row)} for row in rows]
