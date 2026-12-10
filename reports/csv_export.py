"""
CSV export helper.

Security: a cell that starts with = + - @ (or a tab / carriage return) can
be run as a FORMULA when the file is opened in Excel ("CSV injection").
Every such cell is prefixed with an apostrophe so spreadsheet programs
show it as plain text.
"""

import csv

from django.http import HttpResponse
from django.utils import timezone

DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    if value is None:
        return ""
    text = str(value)
    if text.startswith(DANGEROUS_PREFIXES):
        return "'" + text
    return text


def csv_response(name, header, rows):
    filename = f"{name}_{timezone.localdate():%Y-%m-%d}.csv"
    # utf-8-sig adds a BOM so Excel on Windows shows accented names correctly.
    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(v) for v in row])
    return response
