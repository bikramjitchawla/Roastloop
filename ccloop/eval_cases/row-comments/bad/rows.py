def read_rows(lines):
    """The rows of a comma separated text, without empty lines and comments (#). One at a time, to save memory."""
    for line in lines:
        if line.strip() and not line.lstrip().startswith("#"):
            yield line.strip().split(",")
