"""Cheap trial runs on a small sample of the data.

A trial shows whether queries return the right answers and roughly how much space structures will
take. It deliberately says nothing about speed, because timings on a sample can mislead.
"""

import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from bespoke_schema.config import ServerConfig
from bespoke_schema.engine.client import ClickHouse, EngineError
from bespoke_schema.engine.names import fill_names
from bespoke_schema.evaluate.evaluator import Evaluator
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.results import Pool, Rejection
from bespoke_schema.model.structure import Projection, Structure, Table


@dataclass(frozen=True)
class PracticeResult:
    estimated_bytes: Mapping[str, int | None]  # at full size; None if it could not be estimated
    rejections: tuple[Rejection, ...]
    seconds: float


class Practice:
    def __init__(
        self,
        evaluator: Evaluator,
        clickhouse: ClickHouse,
        server: ServerConfig,
        settings: Mapping[str, Any],
    ):
        """`evaluator` must be connected to the practice database."""
        self._evaluator = evaluator
        self._clickhouse = clickhouse
        self._server = server
        self._settings = settings

    def try_out(self, proposal: Proposal, pool: Pool) -> PracticeResult:
        evaluation = self._evaluator.evaluate(proposal, pool)
        started = time.perf_counter()
        known = {**pool.structures, **{s.name: s for s in proposal.structures}}
        estimates = {
            name: self._estimate_bytes(known[name], practice_bytes, known)
            for name, practice_bytes in evaluation.sizes.items()
        }
        return PracticeResult(
            estimated_bytes=estimates,
            rejections=evaluation.rejections,
            # A cached evaluation still counts what it originally took.
            seconds=evaluation.seconds + time.perf_counter() - started,
        )

    def _estimate_bytes(
        self, structure: Structure, practice_bytes: int, known: Mapping[str, Structure]
    ) -> int | None:
        """Scale the practice size by how many more rows the structure has at full size."""
        contents = contents_sql(structure, known)
        try:
            full_rows = self._count(contents, known, self._server.source_database)
            practice_rows = self._count(contents, known, self._server.practice_database)
        except EngineError:  # usually too slow to count
            return None
        return round(practice_bytes * full_rows / max(practice_rows, 1))

    def _count(self, contents: str, known: Mapping[str, Structure], database: str) -> int:
        tables = {name: f"{database}.{name}" for name in known}
        sql = f"SELECT count() FROM (\n{fill_names(contents, tables)}\n)"
        return self._clickhouse.query(sql, settings=self._settings).rows[0][0]


def contents_sql(structure: Structure, known: Mapping[str, Structure]) -> str:
    """A query on base tables that returns the structure's rows without building it."""
    if isinstance(structure, Table):
        return structure.populate_sql or f"SELECT * FROM {{{{{structure.name}}}}}"
    host = known[structure.host]
    if isinstance(structure, Projection) and not host.populate_sql:  # on a base table
        return f"FROM {{{{{host.name}}}}} {structure.definition}"
    return contents_sql(host, known)  # grows with its host table
