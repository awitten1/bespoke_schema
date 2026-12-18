"""Wires the evaluation modules together from a config."""

from dataclasses import asdict, replace

from bespoke_schema.config import Config
from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.engine.names import fill_names
from bespoke_schema.evaluate.builder import Builder
from bespoke_schema.evaluate.cache import EvaluationCache
from bespoke_schema.evaluate.checker import Checker
from bespoke_schema.evaluate.evaluator import Evaluator
from bespoke_schema.evaluate.measurer import Measurer, query_settings
from bespoke_schema.evaluate.practice import Practice
from bespoke_schema.model.workload import Workload
from bespoke_schema.workload.loader import load_base_tables, load_workload


def create_evaluator(config: Config) -> tuple[Workload, Evaluator]:
    clickhouse = ClickHouse(config.server, user="builder")
    source = config.server.source_database
    names = {name: f"{source}.{name}" for name in load_base_tables(config.workload.directory)}

    def fetch_values(sql: str) -> list:
        return [row[0] for row in clickhouse.query(fill_names(sql, names)).rows]

    workload = load_workload(config.workload.directory, config.samples, fetch_values)
    return workload, _connect(config, workload, clickhouse)


def create_explorer(config: Config) -> ClickHouse:
    """The read-only connection for a language model's questions.

    Queries run with the same threads and caches as real measurements.
    """
    settings = query_settings(config.measurement)
    del settings["max_execution_time"]  # this user has its own limit, in users.sql
    return ClickHouse(
        config.server,
        user="explorer",
        database=config.server.source_database,
        settings=settings,
        keep_session=True,
    )


def create_practice(config: Config, workload: Workload) -> Practice:
    """Runs the same steps as a real evaluation, but on the small practice database."""
    server = replace(config.server, source_database=config.server.practice_database)
    measurement = replace(config.measurement, repeats=1)  # practice timings are never used
    practice_config = replace(config, server=server, measurement=measurement)
    clickhouse = ClickHouse(config.server, user="builder")
    return Practice(
        evaluator=_connect(practice_config, _with_practice_values(workload), clickhouse),
        clickhouse=clickhouse,
        server=config.server,
        settings=query_settings(config.measurement),
    )


def _with_practice_values(workload: Workload) -> Workload:
    """Check answers with other values than the real evaluation, because the model can see these."""
    templates = {
        name: replace(
            template, bindings={**template.bindings, "check": template.bindings["practice"]}
        )
        for name, template in workload.templates.items()
    }
    return replace(workload, templates=templates)


def _connect(config: Config, workload: Workload, clickhouse: ClickHouse) -> Evaluator:
    base_tables = workload.base_tables
    builder = Builder(clickhouse, config.server, base_tables)
    cache = EvaluationCache(
        config.workload.data_directory / "evaluation_cache",
        environment={
            "clickhouse": clickhouse.version,
            "host": config.server.host,
            "source_database": config.server.source_database,
            "practice_fraction": config.workload.practice_fraction,
            "scale_factor": config.workload.scale_factor,
            "measurement": asdict(config.measurement),
            "base_tables": [table.create_body for table in base_tables.values()],
        },
    )
    return Evaluator(
        workload=workload,
        builder=builder,
        checker=Checker(clickhouse, builder.source_names, query_settings(config.measurement)),
        measurer=Measurer(clickhouse, config.measurement),
        cache=cache,
    )
