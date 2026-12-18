"""Saves the whole conversation, one JSON object per line, as it happens."""

import json
from pathlib import Path
from typing import Any


class Transcript:
    def __init__(self, path: Path):
        self._path = path

    def add(self, event: str, **details: Any) -> None:
        with self._path.open("a") as file:
            file.write(json.dumps({"event": event, **details}, default=str) + "\n")
