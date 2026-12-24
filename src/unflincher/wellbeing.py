"""Wellbeing scores over time, as geometry for server-rendered SVG. Every coordinate is an SVG
attribute, because the Content-Security-Policy does not allow inline styles."""
from calendar import monthrange
from dataclasses import dataclass
from datetime import date

from unflincher.reflection_output import parse_reflection_output

# The metadata line is the last line of a reflection, so its tail is enough to read the score.
_TAIL_CHARACTERS = 200
_MIN_CURVE_MONTHS = 4
_SPARKLINE_POINTS = 24
_MARKER_LIMIT = 5
_MARKER_GAP = 0.12
_MARKER_MIN_DEVIATION = 5

CURVE_WIDTH = 1000
CURVE_HEIGHT = 300
SPARKLINE_WIDTH = 130
SPARKLINE_HEIGHT = 40


@dataclass(frozen=True)
class ScorePoint:
    entry_id: int
    day: date
    label: str
    score: int


def list_scores(conn, labels: dict[int, str]) -> list[ScorePoint]:
    """The current score of every reflected entry, in canonical archive order."""
    rows = conn.execute(
        "SELECT de.id, de.entry_date, substr(ec.body_text, ?) AS tail FROM diary_entry de "
        "JOIN entry_commentary ec ON ec.id = ("
        "  SELECT MAX(id) FROM entry_commentary WHERE entry_id = de.id AND status = 'ok'"
        ") ORDER BY de.entry_date ASC, de.id ASC",
        (-_TAIL_CHARACTERS,),
    ).fetchall()
    points = []
    for row in rows:
        score = parse_reflection_output(row["tail"]).wellbeing_score
        if score is not None:
            points.append(ScorePoint(
                row["id"], date.fromisoformat(row["entry_date"][:10]), labels.get(row["id"], ""), score
            ))
    return points


def _smooth_path(points: list[tuple[float, float]]) -> str:
    commands = [f"M{points[0][0]:.1f} {points[0][1]:.1f}"]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        middle = (x0 + x1) / 2
        commands.append(f"C{middle:.1f} {y0:.1f} {middle:.1f} {y1:.1f} {x1:.1f} {y1:.1f}")
    return "".join(commands)


def _bounds(scores: list[float]) -> tuple[float, float]:
    """A vertical range that never exaggerates a flat stretch into a dramatic one."""
    low, high = min(scores), max(scores)
    spread = max(high - low, 24)
    middle = (low + high) / 2
    return middle - spread / 2, middle + spread / 2


def build_sparkline(points: list[ScorePoint], entry_id: int) -> dict | None:
    """The scores up to and including one entry, never later ones."""
    index = next((i for i, point in enumerate(points) if point.entry_id == entry_id), None)
    if index is None or index < 1:
        return None
    recent = points[max(0, index + 1 - _SPARKLINE_POINTS):index + 1]
    low, high = _bounds([point.score for point in recent])
    margin = 5
    step = (SPARKLINE_WIDTH - 2 * margin) / (len(recent) - 1)
    coordinates = [
        (margin + i * step,
         SPARKLINE_HEIGHT - margin
         - (point.score - low) / (high - low) * (SPARKLINE_HEIGHT - 2 * margin))
        for i, point in enumerate(recent)
    ]
    return {
        "width": SPARKLINE_WIDTH, "height": SPARKLINE_HEIGHT, "path": _smooth_path(coordinates),
        "x": f"{coordinates[-1][0]:.1f}", "y": f"{coordinates[-1][1]:.1f}",
    }


def _pick_markers(months: list[dict]) -> list[int]:
    """The lowest, highest, and latest month, then the largest turns between them."""
    scores = [month["mean"] for month in months]
    chosen: list[int] = []

    def far_enough(index: int) -> bool:
        return all(abs(months[index]["at"] - months[other]["at"]) >= _MARKER_GAP for other in chosen)

    for index in (len(months) - 1, scores.index(min(scores)), scores.index(max(scores))):
        if far_enough(index):
            chosen.append(index)
    while len(chosen) < _MARKER_LIMIT:
        anchors = sorted({0, *chosen})
        best, deviation = None, _MARKER_MIN_DEVIATION
        for left, right in zip(anchors, anchors[1:]):
            width = months[right]["at"] - months[left]["at"]
            for index in range(left + 1, right):
                ratio = (months[index]["at"] - months[left]["at"]) / width
                expected = scores[left] + (scores[right] - scores[left]) * ratio
                if abs(scores[index] - expected) >= deviation and far_enough(index):
                    best, deviation = index, abs(scores[index] - expected)
        if best is None:
            break
        chosen.append(best)
    return sorted(chosen)


def build_curve(points: list[ScorePoint]) -> dict | None:
    """Monthly averages across the archive, or None while there is too little to show a shape."""
    by_month: dict[tuple[int, int], list[ScorePoint]] = {}
    for point in points:
        by_month.setdefault((point.day.year, point.day.month), []).append(point)
    if len(by_month) < _MIN_CURVE_MONTHS:
        return None

    start, end = points[0].day.replace(day=1), points[-1].day
    end = end.replace(day=monthrange(end.year, end.month)[1])
    span = (end - start).days
    months = []
    for (year, month), members in by_month.items():
        mean = sum(member.score for member in members) / len(members)
        months.append({
            "at": (date(year, month, 15) - start).days / span,
            "mean": mean,
            "entry": min(members, key=lambda member: abs(member.score - mean)),
            "label": f"{year}.{month:02d}",
        })

    low, high = _bounds([month["mean"] for month in months])

    def y_of(score: float) -> float:
        # Leaves room for a label above the highest point and below the lowest one.
        return 0.74 - (score - low) / (high - low) * 0.48

    coordinates = [(month["at"] * CURVE_WIDTH, y_of(month["mean"]) * CURVE_HEIGHT) for month in months]
    line = _smooth_path(coordinates)
    marker_indexes = _pick_markers(months)
    scores = [month["mean"] for month in months]
    essential = {len(months) - 1, scores.index(min(scores)), scores.index(max(scores))}
    markers = []
    for index in marker_indexes:
        month = months[index]
        around = [scores[i] for i in (index - 3, index + 3) if 0 <= i < len(scores)]
        above = month["mean"] >= sum(around) / len(around) if around else True
        markers.append({
            "x": f"{month['at'] * 100:.2f}%", "y": f"{y_of(month['mean']) * 100:.2f}%",
            "score": round(month["mean"]), "month": month["label"],
            "entry_id": month["entry"].entry_id, "title": month["entry"].label,
            "position": "above" if above else "below",
            "anchor": "end" if month["at"] > 0.88 else "start" if month["at"] < 0.12 else "middle",
            "minor": index not in essential,
        })
    years = [
        {"year": year, "x": f"{(date(year, 1, 1) - start).days / span * 100:.2f}%"}
        for year in range(start.year + 1, end.year + 1)
    ]
    return {
        "width": CURVE_WIDTH, "height": CURVE_HEIGHT, "line": line,
        "area": f"{line}L{coordinates[-1][0]:.1f} {CURVE_HEIGHT}L{coordinates[0][0]:.1f} {CURVE_HEIGHT}Z",
        "markers": markers, "years": years,
        # Read by static/js/curve.js. Positions run from 0 to 1.
        "months": [
            {
                "x": round(month["at"], 4), "y": round(y_of(month["mean"]), 4),
                "score": round(month["mean"]), "month": month["label"],
                "entry": month["entry"].entry_id, "title": month["entry"].label,
            }
            for month in months
        ],
        "first": months[0]["label"], "last": months[-1]["label"],
        "low": round(min(scores)), "high": round(max(scores)),
    }
