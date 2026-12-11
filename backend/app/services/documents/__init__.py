"""Reads schedule files into drafts. Pure functions: bytes in, drafts and issues out.

File contents are untrusted data. Nothing here evaluates or follows them.
"""

from dataclasses import dataclass

from app.services.documents.errors import DocumentError
from app.services.documents.lines import parse_lines
from app.services.documents.readers import detect_type, read_csv, read_pdf, read_xlsx
from app.services.documents.rows import ParsedRows, finalize, parse_tables
from app.services.schedule.domain import MAX_ACTIVITIES, ActivityDraft, Issue

__all__ = ["DocumentError", "ParsedDocument", "parse_document"]

NOTHING_FOUND = (
    "No schedule rows found. Use a table with columns such as Activity, Start and End, "
    "or lines such as '07:00 Wake up'."
)


@dataclass
class ParsedDocument:
    file_type: str
    activities: list[ActivityDraft]
    issues: list[Issue]


def parse_document(filename: str, data: bytes) -> ParsedDocument:
    file_type = detect_type(filename, data)
    notes: list[str] = []

    if file_type == "csv":
        parsed = parse_tables([read_csv(data)])
    elif file_type == "xlsx":
        parsed = ParsedRows()
        sheets = read_xlsx(data)
        for index, (title, rows) in enumerate(sheets):
            parsed = parse_tables([rows])
            if parsed.entries:
                if len(sheets) > 1:
                    ignored = len(sheets) - index - 1
                    note = f"Imported the sheet '{title}'."
                    if ignored:
                        note += f" {ignored} later sheet(s) were not read."
                    notes.append(note)
                break
    else:
        tables, lines = read_pdf(data)
        parsed = parse_tables(tables)
        if not parsed.entries:
            parsed = parse_lines(lines)

    if not parsed.entries:
        raise DocumentError(NOTHING_FOUND)
    if len(parsed.entries) > MAX_ACTIVITIES:
        raise DocumentError(f"The file has more than {MAX_ACTIVITIES} activities.")

    activities, issues = finalize(parsed)
    issues = [Issue(severity="warning", message=n) for n in [*notes, *parsed.notes]] + issues
    return ParsedDocument(file_type, activities, issues)
