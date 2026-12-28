from rows import read_rows


def describe(lines):
    rows = read_rows(lines)
    return f"{len(rows)} rows, first: {rows[0][0]}" if rows else "no rows"
