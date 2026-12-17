"""Confirms that a design returns the same answers as the original tables and queries.

Agreement on many parameter values is strong evidence, not a proof of equivalence.
"""

import math
from collections.abc import Iterable, Mapping
from typing import Any

from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.engine.names import fill_names
from bespoke_schema.model.structure import Table
from bespoke_schema.model.workload import Binding, Template

FLOAT_TOLERANCE = 1e-9


class Checker:
    def __init__(
        self,
        clickhouse: ClickHouse,
        source_names: Mapping[str, str],
        settings: Mapping[str, Any],
    ):
        self._clickhouse = clickhouse
        self._source_names = source_names
        self._settings = settings
        self._expected: dict[tuple, list[tuple]] = {}  # original answers, filled in as needed

    def find_mismatch(
        self, template: Template, bound_sql: str, bindings: Iterable[Binding]
    ) -> str | None:
        """Describe the first parameter setting with a different answer, or return None.

        Templates have a fixed row order, so order counts as part of the answer.
        """
        for binding in bindings:
            expected = self._expected_rows(template, binding)
            actual = self._clickhouse.query(bound_sql, binding, self._settings).rows
            if not same_rows(expected, actual):
                return (
                    f"Wrong result for {describe(binding)}: expected {preview(expected)}, "
                    f"got {preview(actual)}"
                )
        return None

    def find_layout_problem(self, layout: Table, full_name: str) -> str | None:
        """Check that a new layout of a base table kept every row and column."""
        source = self._source_names[layout.replaces]
        database, table = source.split(".")
        columns = self._clickhouse.query(
            "SELECT name, type FROM system.columns "
            "WHERE database = {database:String} AND table = {table:String}",
            {"database": database, "table": table},
        ).rows
        # Casting to the original types lets a layout use narrower types if nothing is lost.
        casts = ", ".join(f"CAST({name}, '{kind}')" for name, kind in columns)
        fingerprint = f"SELECT count(), sum(cityHash64({casts})) FROM "
        if self._clickhouse.query(fingerprint + source).rows != (
            self._clickhouse.query(fingerprint + full_name).rows
        ):
            return f"Its contents differ from '{layout.replaces}'. Keep every row and column."
        return None

    def _expected_rows(self, template: Template, binding: Binding) -> list[tuple]:
        key = (template.name, tuple(sorted(binding.items())))
        if key not in self._expected:
            original = fill_names(template.sql, self._source_names)
            self._expected[key] = self._clickhouse.query(original, binding, self._settings).rows
        return self._expected[key]


def same_rows(expected: list[tuple], actual: list[tuple]) -> bool:
    return len(expected) == len(actual) and all(
        len(left) == len(right) and all(map(same_value, left, right))
        for left, right in zip(expected, actual, strict=True)
    )


def same_value(expected: Any, actual: Any) -> bool:
    if isinstance(expected, float) and isinstance(actual, float):
        both_nan = math.isnan(expected) and math.isnan(actual)
        return both_nan or math.isclose(expected, actual, rel_tol=FLOAT_TOLERANCE)
    return expected == actual


def describe(binding: Binding) -> str:
    return ", ".join(f"{name}={value}" for name, value in binding.items())


def preview(rows: list[tuple]) -> str:
    if not rows:
        return "no rows"
    first = ", ".join(str(value) for value in rows[0])
    return f"{len(rows)} rows starting with ({first})"
