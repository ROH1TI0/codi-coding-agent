from .reader import read_header, read_rows


def column(text, name):
    """Return the named column as floats."""
    index = read_header(text).index(name)
    rows = read_rows(text)[1:]  # skip header
    return [float(row[index]) for row in rows if row]


def column_mean(text, name):
    values = column(text, name)
    return sum(values) / len(values) if values else None
