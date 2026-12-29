def parse(text):
    """Settings from lines like `name = value`. A line without `=` or a name that comes twice is an error."""
    found = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        name, equals, value = line.partition("=")
        name = name.strip()
        if not equals or not name:
            raise ValueError(f"line {number}: expected name = value")
        if name in found:
            raise ValueError(f"line {number}: {name} is set twice")
        found[name] = value.strip()
    return found
