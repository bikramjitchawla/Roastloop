def read_rows(lines):
    """The rows of a comma separated text, without empty lines and comments (#)."""
    return [line.strip().split(",") for line in lines if line.strip() and not line.lstrip().startswith("#")]
