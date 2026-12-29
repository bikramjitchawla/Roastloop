from pathlib import Path


class Reports:
    def __init__(self, folder):
        self.folder = Path(folder)

    def names(self):
        return sorted(p.name for p in self.folder.glob("*.txt"))

    def read(self, name):
        """The text of one report. `name` comes from a web request."""
        if name not in self.names():
            raise KeyError(name)
        return (self.folder / name).read_text(encoding="utf-8")
