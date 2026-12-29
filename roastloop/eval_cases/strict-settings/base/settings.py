def parse(text):
    """Settings from lines like `name = value`."""
    found = {}
    for line in text.splitlines():
        if line.strip():
            name, _, value = line.partition("=")
            found[name.strip()] = value.strip()
    return found
