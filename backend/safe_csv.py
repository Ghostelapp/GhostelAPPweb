"""Keep spreadsheet applications from interpreting exported user text as formulas."""
import csv
import re


def spreadsheet_safe(value):
    if not isinstance(value, str):
        return value
    # Leading whitespace/control characters can be ignored by spreadsheet parsers.
    normalized = re.sub(r'^[\s\x00-\x1f\ufeff]+', '', value)
    if value.startswith(('\t', '\r', '\n')) or normalized.startswith(('=', '+', '-', '@', '＝', '＋', '－', '＠')):
        return "'" + value
    return value


class SpreadsheetSafeWriter:
    def __init__(self, stream):
        self._writer = csv.writer(stream)

    def writerow(self, row):
        return self._writer.writerow([spreadsheet_safe(value) for value in row])
