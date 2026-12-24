"""One-time historical import: 豆伴 (Tofu) Chrome-extension Excel export -> diary_entry.

Required columns (verified against the real export): 标题, 链接, 创建时间, 修改时间, 内容.
Per technical design §4 边界情况: fails loudly listing missing columns rather than silently
partial-importing.
"""
import re
from datetime import datetime
from zipfile import BadZipFile

import openpyxl
from bs4 import BeautifulSoup
from openpyxl.utils.exceptions import InvalidFileException

from unflincher.sanitize import sanitize_diary_html

REQUIRED_COLUMNS = ["标题", "链接", "创建时间", "修改时间", "内容"]
SHEET_NAME = "日记"

_EMPTY_P_RE = re.compile(r"<p>\s*</p>")
_REPEATED_HR_RE = re.compile(r"(<hr\s*/?>\s*){2,}")


class ImportFormatError(Exception):
    """The workbook cannot be imported as it stands. Nothing was written."""


class MissingColumnsError(ImportFormatError):
    def __init__(self, missing: list[str]):
        self.missing = missing
        super().__init__(f"Excel import missing required columns: {', '.join(missing)}")


def derive_plain_text(html: str) -> str:
    return BeautifulSoup(html, "lxml").get_text(separator="\n").strip()


def _clean_import_artifacts(html: str) -> str:
    html = _EMPTY_P_RE.sub("", html)
    html = _REPEATED_HR_RE.sub("<hr>", html)
    return html


def _load_rows(path: str) -> list[tuple]:
    try:
        workbook = openpyxl.load_workbook(path, data_only=True)
    except (InvalidFileException, BadZipFile, KeyError) as exc:
        raise ImportFormatError(f"{path} is not a readable .xlsx workbook") from exc
    if SHEET_NAME not in workbook.sheetnames:
        raise ImportFormatError(
            f"workbook has no {SHEET_NAME!r} sheet (found: {', '.join(workbook.sheetnames)})"
        )
    rows = list(workbook[SHEET_NAME].iter_rows(values_only=True))
    if not rows:
        raise ImportFormatError(f"the {SHEET_NAME!r} sheet is empty")
    return rows


def _entry_date(value, row_number: int) -> str:
    """entry_date drives the archive's chronology and every date shown in the app, so a missing or
    unreadable one must stop the import instead of being stored as text like 'None'."""
    text = str(value).strip() if value is not None else ""
    try:
        # Stored text sorts by its YYYY-MM-DD prefix, so other ISO spellings are not usable either.
        if datetime.fromisoformat(text).date().isoformat() != text[:10]:
            raise ValueError
    except ValueError:
        raise ImportFormatError(
            f"row {row_number} has an unreadable 创建时间 value: {value!r}"
        ) from None
    return text


def _identity(url: str | None, title: str, raw_html: str, entry_date: str) -> tuple:
    return (url, entry_date) if url else (title, raw_html, entry_date)


def import_excel(path: str, conn) -> int:
    """Import every row not already in the archive, all or nothing, and return how many were added.
    Rows are compared only with earlier imports, never with each other, so one export can never lose
    an entry and running the same export again adds nothing."""
    rows = _load_rows(path)
    header = [str(h).strip() if h is not None else "" for h in rows[0]]

    missing = [col for col in REQUIRED_COLUMNS if col not in header]
    if missing:
        raise MissingColumnsError(missing)

    col_index = {name: header.index(name) for name in REQUIRED_COLUMNS}
    imported = 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        existing = {
            _identity(r["douban_url"], r["title"], r["content_html_raw"], r["entry_date"])
            for r in conn.execute(
                "SELECT douban_url, title, content_html_raw, entry_date FROM diary_entry "
                "WHERE source = 'import'"
            )
        }
        for row_number, row in enumerate(rows[1:], start=2):
            if all(cell is None for cell in row):
                continue
            title = str(row[col_index["标题"]] or "")
            url = row[col_index["链接"]] or None
            modified = row[col_index["修改时间"]]
            raw_html = str(row[col_index["内容"]] or "")
            entry_date = _entry_date(row[col_index["创建时间"]], row_number)
            if _identity(url, title, raw_html, entry_date) in existing:
                continue

            clean_html = _clean_import_artifacts(sanitize_diary_html(raw_html))
            content_text = derive_plain_text(clean_html)

            conn.execute(
                "INSERT INTO diary_entry (title, content_html_raw, content_html, content_text, "
                "entry_date, source, douban_url, source_modified_at) "
                "VALUES (?, ?, ?, ?, ?, 'import', ?, ?)",
                (title, raw_html, clean_html, content_text, entry_date, url, str(modified) if modified else None),
            )
            imported += 1
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return imported
