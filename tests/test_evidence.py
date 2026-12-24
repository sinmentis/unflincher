"""Quotations, wellbeing scores, and report layout: what the pages show as evidence."""
from datetime import date

import pytest

from unflincher.quotes import as_json, extract_quotes, link_quotes
from unflincher.report_layout import layout_report
from unflincher.wellbeing import ScorePoint, build_curve, build_sparkline


def _entry(entry_id, day, text, label="Entry"):
    return {"id": entry_id, "entry_date": day, "content_text": text, "label": label}


@pytest.mark.parametrize(("text", "expected"), [
    ("You wrote “the kettle was still warm”.", ["the kettle was still warm"]),
    ('Straight "quote marks work" too.', ["quote marks work"]),
    ("Sie schrieben „noch nicht ganz fertig“.", ["noch nicht ganz fertig"]),
    ("Vous écrivez « pas encore prête ».", ["pas encore prête"]),
    ("你说“我没有先确定再动”。", ["我没有先确定再动"]),
    ("「もう少し待つ」と書いた。", ["もう少し待つ"]),
    ("The word “enough” is emphasis, not evidence.", []),
    ("你说“算了”。", []),
    ("“Twice over” and again “Twice over”.", ["Twice over"]),
])
def test_quotations_are_read_in_every_quotation_style(text, expected):
    assert extract_quotes(text) == expected


def test_only_word_for_word_quotations_are_linked():
    entries = [_entry(1, "2024-01-05", "The kettle was still warm.")]
    text = "“kettle was still warm” but never “the kettle had gone cold”."
    assert as_json(link_quotes(text, entries)) == [
        {"text": "kettle was still warm", "entry": 1, "day": "2024-01-05", "date": "2024.01"}
    ]


def test_a_quotation_keeps_the_words_around_it():
    entries = [_entry(1, "2024-01-05", "Another day.\n" + "one two " * 20 + "still warm" + " three four" * 20)]
    [link] = link_quotes("“still warm”", entries)
    assert link.before.startswith("…") and link.before.endswith("two ")
    assert link.after.startswith(" three") and link.after.endswith("…")
    assert "Another" not in link.before
    assert all(word in {"one", "two"} for word in link.before.strip("… ").split())

    [short] = link_quotes("“我没有先确定再动”", [_entry(1, "2024-01-05", "填完才发现，我没有先确定再动。")])
    assert (short.before, short.after) == ("填完才发现，", "。")


def test_a_repeated_phrase_prefers_the_open_entry_then_the_named_date_then_the_oldest():
    entries = [
        _entry(1, "2022-01-01", "wait and see"),
        _entry(2, "2023-01-01", "wait and see"),
        _entry(3, "2024-01-01", "wait and see"),
    ]
    assert link_quotes("“wait and see”", entries, prefer_id=3)[0].entry_id == 3
    assert link_quotes("On 2023-01-01: “wait and see”", entries)[0].entry_id == 2
    assert link_quotes("“wait and see”", entries)[0].entry_id == 1


def test_a_report_splits_into_a_conclusion_and_sections_with_evidence():
    entries = [_entry(1, "2024-01-05", "I will decide in spring.", "Spring")]
    report = layout_report(
        "# You wait for *spring*.\n\nOpening.\n\n## Waiting\n\n“decide in spring”\n\n### Detail\n\nMore.",
        entries,
    )
    assert report["conclusion"] == "You wait for spring."
    opening, waiting = report["sections"]
    assert opening["html"].strip() == "<p>Opening.</p>"
    assert opening["evidence"] == []
    assert "<h2>Waiting</h2>" in waiting["html"]
    assert "<h3>Detail</h3>" in waiting["html"]
    assert [link.title for link in waiting["evidence"]] == ["Spring"]


@pytest.mark.parametrize("body", ["Just prose.", "## Waiting\n\nOlder report.", "```\n# not a title\n```"])
def test_reports_without_a_leading_title_still_render_whole(body):
    report = layout_report(body, [])
    assert report["conclusion"] is None
    assert len(report["sections"]) == 1


def _points(scores, *, months=True):
    return [
        ScorePoint(i + 1, date(2024 + i // 12, i % 12 + 1, 10) if months else date(2024, 1, i + 1), f"E{i}", score)
        for i, score in enumerate(scores)
    ]


def test_the_sparkline_never_uses_later_scores():
    points = _points([40, 50, 60, 90])
    assert build_sparkline(points, 3) == build_sparkline(points[:3], 3)
    assert build_sparkline(points, 1) is None
    assert build_sparkline(points, 99) is None


def test_the_curve_needs_four_months_and_marks_its_extremes_and_latest_month():
    assert build_curve([]) is None
    assert build_curve(_points([50, 50, 50, 50, 50], months=False)) is None
    curve = build_curve(_points([50, 48, 30, 45, 55, 60, 82, 70, 66, 64, 63, 62]))
    assert (curve["first"], curve["last"], curve["low"], curve["high"]) == ("2024.01", "2024.12", 30, 82)
    assert [month["score"] for month in curve["months"]][:3] == [50, 48, 30]
    assert all(0 <= month[axis] <= 1 for month in curve["months"] for axis in "xy")
    marked = {marker["score"]: marker for marker in curve["markers"]}
    assert {30, 82, 62} <= set(marked)
    assert marked[82]["position"] == "above"
    assert marked[30]["position"] == "below"


def test_a_flat_stretch_is_not_stretched_into_drama():
    curve = build_curve(_points([50, 51, 50, 51, 50]))
    heights = [float(marker["y"].rstrip("%")) for marker in curve["markers"]]
    assert max(heights) - min(heights) < 5


@pytest.mark.parametrize("title, phrased", [
    ("你等确定等了两年多，最后是把事情改小才动的。", True),
    ("这一句中间没有任何停顿所以无论如何都放不进一行里面", False),
])
def test_a_conclusion_breaks_at_punctuation_only_when_its_clauses_fit(title, phrased):
    assert layout_report(f"# {title}\n\nBody.", [])["is_phrased"] is phrased
