class Alert:
    def __init__(self, text, tags=None):
        self.text = text
        self.tags = list(tags or [])

    def tag(self, name):
        if name not in self.tags:
            self.tags.append(name)
