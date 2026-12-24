"""Turns a stored Life Report into the page's shape: a conclusion, then sections with the journal
passages each one quotes. Older reports without a leading title or headings still render whole."""
import re

from markdown_it import MarkdownIt

from unflincher.quotes import link_quotes
from unflincher.sanitize import render_ai_markdown
from unflincher.text_metrics import contains_cjk

_EVIDENCE_LIMIT = 4
_CLAUSE_LIMIT = 14
_CLAUSE_END = re.compile("[，。、；：！？,.;:!? ]")
_md = MarkdownIt("commonmark", {"html": False})


def _plain_text(inline_token) -> str:
    return "".join(
        child.content if child.type in ("text", "code_inline") else " " if child.type == "softbreak" else ""
        for child in inline_token.children or []
    ).strip()


def layout_report(body_text: str, entries: list) -> dict:
    """{"conclusion": str | None, "is_phrased": bool, "sections": [{"html", "evidence"}]}. A phrased
    conclusion is a CJK one whose clauses each fit on a line, so it can break after its punctuation."""
    lines = body_text.splitlines()
    headings = [
        (int(token.tag[1:]), token.map[0], token.map[1], _plain_text(tokens[index + 1]))
        for tokens in [_md.parse(body_text)]
        for index, token in enumerate(tokens)
        if token.type == "heading_open" and token.level == 0
    ]

    conclusion = None
    start = 0
    first_line = next((i for i, line in enumerate(lines) if line.strip()), 0)
    if headings and headings[0][0] == 1 and headings[0][1] == first_line and headings[0][3]:
        conclusion = headings[0][3]
        start = headings[0][2]
        headings = headings[1:]

    top_level = min((level for level, *_ in headings), default=1)
    breaks = [line for level, line, *_ in headings if level == top_level]
    bounds = [start, *breaks, len(lines)]
    sections = []
    for begin, finish in zip(bounds, bounds[1:]):
        source = "\n".join(lines[begin:finish]).strip()
        if not source:
            continue
        sections.append({
            # The page heading is h1, so the report's own top level becomes h2.
            "html": render_ai_markdown(source, heading_offset=2 - top_level),
            "evidence": link_quotes(source, entries)[:_EVIDENCE_LIMIT],
        })
    is_phrased = contains_cjk(conclusion or "") and (
        max(map(len, _CLAUSE_END.split(conclusion))) <= _CLAUSE_LIMIT
    )
    return {"conclusion": conclusion, "is_phrased": is_phrased, "sections": sections}
