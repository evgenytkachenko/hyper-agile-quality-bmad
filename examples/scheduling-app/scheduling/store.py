import json
from pathlib import Path


class Store:
    """JSON file storage. load() always reads from disk."""

    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        return json.loads(self.path.read_text()) if self.path.exists() else []

    def save(self, appointments):
        self.path.write_text(json.dumps(appointments))
