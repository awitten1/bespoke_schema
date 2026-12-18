"""Answers the model's questions about the database, as plain text it can read."""

import time
from collections.abc import Mapping
from typing import Any

from bespoke_schema.engine.client import ClickHouse, EngineError, QueryResult
from bespoke_schema.engine.names import fill_names, referenced_tables
from bespoke_schema.evaluate.practice import Practice, PracticeResult
from bespoke_schema.evaluate.validator import find_problems
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.results import Design, Pool
from bespoke_schema.model.workload import Workload
from bespoke_schema.propose.llm.submission import read_submission
from bespoke_schema.workload.data_loader import QUERY_HISTORY

MAX_ROWS = 200
MAX_CHARACTERS = 12_000
MAX_ERROR_CHARACTERS = 1_500


class Questions:
    def __init__(
        self,
        explorer: ClickHouse,
        practice: Practice,
        workload: Workload,
        databases: tuple[str, str, str],
        storage_limit: float,
    ):
        """`explorer` must be a read-only user, because it runs whatever the model writes."""
        self._storage_limit = storage_limit
        self._explorer = explorer
        self._practice = practice
        self._workload = workload
        self._databases = databases
        self._source_names = {
            name: f"{databases[0]}.{name}" for name in (*workload.base_tables, QUERY_HISTORY)
        }
        self.asked = 0
        self.seconds = 0.0  # database time used

    def answer(self, tool: str, content: Mapping[str, Any], pool: Pool) -> str:
        self.asked += 1
        match tool:
            case "run_query":
                return self._run_query(content["sql"])
            case "practice_run":
                return self._practice_run(content, pool)
            case _:
                return f"There is no tool called '{tool}'."

    def read(self, content: Mapping[str, Any], pool: Pool) -> tuple[Proposal, list[str]]:
        """Read a submission. It can be used only if the list of problems is empty."""
        proposal, problems = read_submission(content, self._workload, self._storage_limit)
        problems += find_problems(proposal, self._workload, pool.structures, self._databases)
        return proposal, problems

    def _run_query(self, sql: str) -> str:
        if unknown := referenced_tables(sql) - set(self._source_names):
            return f"Error: unknown tables {sorted(unknown)}. Use {sorted(self._source_names)}."
        started = time.perf_counter()
        try:
            return format_rows(self._explorer.query(fill_names(sql, self._source_names)))
        except EngineError as error:
            return f"Error: {str(error)[:MAX_ERROR_CHARACTERS]}"
        finally:
            self.seconds += time.perf_counter() - started

    def _practice_run(self, content: Mapping[str, Any], pool: Pool) -> str:
        proposal, problems = self.read(content, pool)
        if problems:
            return format_problems(problems)
        result = self._practice.try_out(proposal, pool)
        self.seconds += result.seconds
        base_sizes = {name: pool.sizes[name] for name in self._workload.base_tables}
        return format_practice(result, proposal.designs[0], base_sizes)


def format_rows(result: QueryResult) -> str:
    if not result.columns:
        return "Done."
    lines = ["\t".join(result.columns)]
    lines += ["\t".join(str(value) for value in row) for row in result.rows[:MAX_ROWS]]
    text = "\n".join(lines)
    if len(text) > MAX_CHARACTERS:
        text = text[:MAX_CHARACTERS] + "\n(cut off: the result is too long)"
    elif len(result.rows) > MAX_ROWS:
        text += f"\n(cut off: only the first {MAX_ROWS} rows are shown)"
    return (
        f"{text}\n(read {result.rows_read:,} rows and {result.bytes_read:,} bytes "
        f"in {result.milliseconds:.1f} ms)"
    )


def format_problems(problems: list[str]) -> str:
    return "Nothing was run. Fix these problems:\n- " + "\n- ".join(problems)


def format_practice(result: PracticeResult, design: Design, base_sizes: Mapping[str, int]) -> str:
    lines = ["Estimated size on the full data:"]
    for name, size in result.estimated_bytes.items():
        lines.append(f"- {name}: {'unknown' if size is None else f'{size:,} bytes'}")
    lines.append(
        f"Estimated total storage: {_describe_fit(design, result.estimated_bytes, base_sizes)}"
    )
    if result.rejections:
        lines.append("Failed:")
        lines += [f"- {r.subject}: {r.reason[:MAX_ERROR_CHARACTERS]}" for r in result.rejections]
    else:
        lines.append("Every structure was built, and every query gave the right answers.")
    return "\n".join(lines)


def _describe_fit(
    design: Design, estimated_bytes: Mapping[str, int | None], base_sizes: Mapping[str, int]
) -> str:
    added = [estimated_bytes.get(name) for name in design.structures - set(base_sizes)]
    if None in added:
        return "unknown, because a structure failed or could not be estimated"
    base_bytes = sum(base_sizes.values())
    ratio = (base_bytes + sum(added)) / base_bytes
    fits = "within" if ratio <= design.storage_limit else "OVER"
    return f"{ratio:.3f}x the base tables, {fits} the {design.storage_limit:g}x limit"
