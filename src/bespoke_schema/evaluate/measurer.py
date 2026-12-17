"""Times queries in a way that is repeatable.

Caches that remember earlier answers are turned off. Data files stay in the operating system's
memory cache, so these are "warm" timings.
"""

from collections.abc import Sequence
from statistics import mean, median
from typing import Any

from bespoke_schema.config import MeasurementConfig
from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.model.results import Latency
from bespoke_schema.model.workload import Binding


def query_settings(measurement: MeasurementConfig) -> dict[str, Any]:
    return {
        "max_threads": measurement.max_threads,
        "max_execution_time": measurement.timeout_seconds,
        "use_query_cache": 0,
        "use_query_condition_cache": 0,
        "use_uncompressed_cache": 0,
    }


class Measurer:
    def __init__(self, clickhouse: ClickHouse, measurement: MeasurementConfig):
        self._clickhouse = clickhouse
        self._repeats = measurement.repeats
        self._settings = query_settings(measurement)

    def measure(self, bound_sql: str, bindings: Sequence[Binding]) -> Latency:
        """Take the median over repeats for each binding, then the mean over bindings."""
        per_binding = [self._measure_one(bound_sql, binding) for binding in bindings]
        return Latency(
            milliseconds=mean(latency.milliseconds for latency in per_binding),
            rows_read=mean(latency.rows_read for latency in per_binding),
            bytes_read=mean(latency.bytes_read for latency in per_binding),
        )

    def _measure_one(self, bound_sql: str, binding: Binding) -> Latency:
        self._clickhouse.query(bound_sql, binding, self._settings)  # warm-up
        results = [
            self._clickhouse.query(bound_sql, binding, self._settings) for _ in range(self._repeats)
        ]
        return Latency(
            milliseconds=median(result.milliseconds for result in results),
            rows_read=results[-1].rows_read,
            bytes_read=results[-1].bytes_read,
        )
