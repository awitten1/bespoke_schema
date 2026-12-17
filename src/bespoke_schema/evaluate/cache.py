"""Remembers evaluation results on disk, so repeated experiments do not rebuild everything.

A cached result keeps the seconds it originally took. The search charges those again, so
proposers cannot gain from running second.
"""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from bespoke_schema.model.results import Evaluation

EVALUATION = TypeAdapter(Evaluation)


class EvaluationCache:
    def __init__(self, directory: Path, environment: dict[str, Any]):
        """`environment` is everything shared by all results, such as the server version."""
        self._directory = directory
        self._environment = environment
        directory.mkdir(parents=True, exist_ok=True)

    def path_for(self, *inputs: Any) -> Path:
        content = json.dumps([self._environment, *inputs], sort_keys=True, default=_to_json)
        return self._directory / f"{hashlib.sha256(content.encode()).hexdigest()[:24]}.json"

    def read(self, path: Path) -> Evaluation | None:
        return EVALUATION.validate_json(path.read_bytes()) if path.exists() else None

    def write(self, path: Path, evaluation: Evaluation) -> None:
        path.write_bytes(EVALUATION.dump_json(evaluation, indent=2))


def _to_json(value: Any) -> Any:
    if isinstance(value, frozenset):
        return sorted(value)
    if hasattr(value, "__dataclass_fields__"):
        return {"type": type(value).__name__, **asdict(value)}
    return str(value)
