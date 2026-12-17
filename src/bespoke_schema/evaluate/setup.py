"""Wires the evaluation modules together from a config."""

from dataclasses import asdict

from bespoke_schema.config import Config
from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.engine.names import fill_names
from bespoke_schema.evaluate.builder import Builder
from bespoke_schema.evaluate.cache import EvaluationCache
from bespoke_schema.evaluate.checker import Checker
from bespoke_schema.evaluate.evaluator import Evaluator
from bespoke_schema.evaluate.measurer import Measurer, query_settings
from bespoke_schema.model.workload import Workload
from bespoke_schema.workload.loader import load_base_tables, load_workload


def create_evaluator(config: Config) -> tuple[Workload, Evaluator]:
    clickhouse = ClickHouse(config.server, user="builder")
    base_tables = load_base_tables(config.workload.directory)
    builder = Builder(clickhouse, config.server, base_tables)

    def fetch_values(sql: str) -> list:
        return [row[0] for row in clickhouse.query(fill_names(sql, builder.source_names)).rows]

    workload = load_workload(config.workload.directory, config.samples, fetch_values)
    cache = EvaluationCache(
        config.workload.data_directory / "evaluation_cache",
        environment={
            "clickhouse": clickhouse.version,
            "host": config.server.host,
            "scale_factor": config.workload.scale_factor,
            "measurement": asdict(config.measurement),
            "base_tables": [table.create_body for table in base_tables.values()],
        },
    )
    evaluator = Evaluator(
        workload=workload,
        builder=builder,
        checker=Checker(clickhouse, builder.source_names, query_settings(config.measurement)),
        measurer=Measurer(clickhouse, config.measurement),
        cache=cache,
    )
    return workload, evaluator
