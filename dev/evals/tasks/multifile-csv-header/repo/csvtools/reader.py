import csv
import io


def read_header(text):
    return next(csv.reader(io.StringIO(text)))


def read_rows(text):
    """Return data rows as lists of strings, without the header row."""
    rows = list(csv.reader(io.StringIO(text)))
    return rows[1:]
