def parse(text):
    """Settings from lines like `name = value`. A line without `=` is an error."""
    found = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        name, equals, value = line.partition("=")
        name = name.strip()
        if not equals or not name:
            raise ValueError(f"line {number}: expected name = value")
        found[name] = value.strip()
    return found
