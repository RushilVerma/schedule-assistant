"""Builds small schedule files in memory."""

import io
from datetime import time

import openpyxl
from fpdf import FPDF

CSV_SCHEDULE = b"""Activity,Start,End,Category,Priority,Days,Notes
Wake up,07:00,07:15,,,daily,
Gym,07:15,08:30,health,high,weekdays,Leg day on Friday
Coding,08:45,09:30,learning,,daily,
HLD,09:30,11:00,,,daily,
Job search,13:30,15:00,,,mon-fri,
Project work,15:00,18:00,project,high,daily,
Sleep,23:00,07:00,sleep,,daily,
"""


def xlsx(rows: list[list]) -> bytes:
    workbook = openpyxl.Workbook()
    for row in rows:
        workbook.active.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def xlsx_schedule() -> bytes:
    return xlsx(
        [
            ["My timetable"],
            [],
            ["Task", "From", "To"],
            ["Wake up", time(7, 0), time(7, 15)],
            ["Coding", time(8, 45), time(9, 30)],
        ]
    )


def _new_pdf() -> FPDF:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    return pdf


def pdf_lines(lines: list[str]) -> bytes:
    pdf = _new_pdf()
    for line in lines:
        pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def pdf_table(rows: list[list[str]]) -> bytes:
    pdf = _new_pdf()
    with pdf.table() as table:
        for values in rows:
            row = table.row()
            for value in values:
                row.cell(value)
    return bytes(pdf.output())
