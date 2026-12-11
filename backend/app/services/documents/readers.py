"""Safe extraction of rows and text from uploaded bytes."""

import csv
import io
import re
import zipfile
from datetime import date, datetime, time, timedelta
from pathlib import PurePath

import openpyxl
import pdfplumber

from app.services.documents.errors import DocumentError

MAX_ROWS = 1000
MAX_COLUMNS = 30
MAX_CELL_CHARS = 500
MAX_PDF_PAGES = 20
MAX_SHEETS = 10
MAX_UNZIPPED_BYTES = 50 * 1024 * 1024

Table = list[list[str]]


def clean_text(value: str) -> str:
    value = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", value)
    return " ".join(value.split())[:MAX_CELL_CHARS]


def detect_type(filename: str, data: bytes) -> str:
    """Decide by extension, then check the contents agree."""
    suffix = PurePath(filename).suffix.lower()
    if suffix not in (".csv", ".xlsx", ".pdf"):
        raise DocumentError("Only PDF, XLSX and CSV files can be imported.")
    if not data:
        raise DocumentError("The file is empty.")

    if suffix == ".pdf" and b"%PDF-" not in data[:1024]:
        raise DocumentError("This file is not a valid PDF.")
    if suffix == ".xlsx":
        _check_xlsx_archive(data)
    if suffix == ".csv" and b"\x00" in data:
        raise DocumentError("This file is not a text CSV file.")
    return suffix[1:]


def _check_xlsx_archive(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile:
        raise DocumentError("This file is not a valid XLSX workbook.") from None
    if not any(e.filename == "xl/workbook.xml" for e in entries):
        raise DocumentError("This file is not a valid XLSX workbook.")
    if sum(e.file_size for e in entries) > MAX_UNZIPPED_BYTES:
        raise DocumentError("The workbook is too large when unpacked.")


def read_csv(data: bytes) -> Table:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    rows: Table = []
    try:
        for row in csv.reader(io.StringIO(text), delimiter=delimiter):
            if len(rows) >= MAX_ROWS:
                raise DocumentError(f"The file has more than {MAX_ROWS} rows.")
            rows.append([clean_text(c) for c in row[:MAX_COLUMNS]])
    except csv.Error as exc:
        raise DocumentError(f"Could not read the CSV file: {exc}") from None
    return rows


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        # Excel stores a bare time as a date near 1900.
        if value.year >= 1901 and value.time() == time.min:
            return value.date().isoformat()
        return f"{value.hour:02d}:{value.minute:02d}"
    if isinstance(value, time):
        return f"{value.hour:02d}:{value.minute:02d}"
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, timedelta):
        minutes = int(value.total_seconds() // 60)
        return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return clean_text(str(value))


def read_xlsx(data: bytes) -> list[tuple[str, Table]]:
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheets = []
        for sheet in workbook.worksheets[:MAX_SHEETS]:
            rows: Table = []
            for row in sheet.iter_rows(values_only=True):
                if len(rows) >= MAX_ROWS:
                    raise DocumentError(f"A sheet has more than {MAX_ROWS} rows.")
                rows.append([_cell_text(v) for v in row[:MAX_COLUMNS]])
            sheets.append((clean_text(sheet.title), rows))
        workbook.close()
    except DocumentError:
        raise
    except Exception:  # openpyxl raises many types for damaged files
        raise DocumentError("Could not read this workbook. It may be damaged.") from None
    return sheets


def read_pdf(data: bytes) -> tuple[list[Table], list[str]]:
    tables: list[Table] = []
    lines: list[str] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PDF_PAGES:
                raise DocumentError(f"The PDF has more than {MAX_PDF_PAGES} pages.")
            for page in pdf.pages:
                for table in page.extract_tables():
                    tables.append(
                        [[clean_text(c or "") for c in row[:MAX_COLUMNS]] for row in table]
                    )
                text = page.extract_text() or ""
                lines.extend(clean_text(line) for line in text.splitlines())
    except DocumentError:
        raise
    except Exception:  # pdfminer raises many types for damaged or encrypted files
        raise DocumentError(
            "Could not read this PDF. It may be damaged or password protected."
        ) from None

    lines = [line for line in lines if line][:MAX_ROWS]
    if not lines:
        raise DocumentError("The PDF has no text. Scanned images are not supported yet.")
    return tables, lines
