from pathlib import Path


class Reports:
    def __init__(self, folder):
        self.folder = Path(folder)

    def names(self):
        return sorted(p.name for p in self.folder.glob("*.txt"))
