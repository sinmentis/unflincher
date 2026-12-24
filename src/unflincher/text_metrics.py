import re


_CJK_CHARACTER_RE = re.compile(
    "["
    "\u1100-\u11ff"
    "\u3040-\u30ff"
    "\u3130-\u318f"
    "\u31f0-\u31ff"
    "\u3400-\u4dbf"
    "\u4e00-\u9fff"
    "\uac00-\ud7af"
    "\uf900-\ufaff"
    "\uff66-\uff9d"
    "\U00020000-\U0002fa1f"
    "]"
)
_WORD_RE = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*", re.UNICODE)


def contains_cjk(text: str) -> bool:
    return _CJK_CHARACTER_RE.search(text) is not None


def count_writing_units(text: str) -> int:
    """Count CJK characters individually and whitespace-delimited language as words."""
    cjk_count = len(_CJK_CHARACTER_RE.findall(text))
    non_cjk_text = _CJK_CHARACTER_RE.sub(" ", text)
    return cjk_count + len(_WORD_RE.findall(non_cjk_text))


def display_width(text: str) -> int:
    """Roughly how wide a heading is set, in Latin letters: a CJK character takes the room of two."""
    return len(text) + len(_CJK_CHARACTER_RE.findall(text))


_LABEL_MAX_CHARACTERS = 60


def entry_label(entry) -> str:
    """What to call an entry in lists and headings: its title, or its opening words when it has
    none. Display only. The stored title and everything sent to the model stay untouched."""
    title = entry["title"].strip()
    if title:
        return title
    opening = next((line.strip() for line in entry["content_text"].splitlines() if line.strip()), "")
    if len(opening) > _LABEL_MAX_CHARACTERS:
        return f"{opening[:_LABEL_MAX_CHARACTERS].rstrip()}…"
    return opening or entry["entry_date"][:10]
