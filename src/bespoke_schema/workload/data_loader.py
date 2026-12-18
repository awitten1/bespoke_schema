"""Creates the source data: generate TPC-H with DuckDB, then load it into ClickHouse."""

from pathlib import Path

import duckdb

from bespoke_schema.config import Config
from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.engine.names import fill_names
from bespoke_schema.workload.loader import (
    load_base_tables,
    load_practice_keys,
    sample_query_history,
)

QUERY_HISTORY = "query_history"  # stored with the source tables, but not one of them


def load_source_data(admin: ClickHouse, config: Config) -> dict[str, int]:
    """Replace every source table. Returns the number of rows loaded into each."""
    tables = load_base_tables(config.workload.directory)
    parquet_files = generate_parquet(config, list(tables))
    _drop_tables(admin, config.server.source_database)

    row_counts = {}
    for name, table in tables.items():
        full_name = f"{config.server.source_database}.{name}"
        admin.command(f"CREATE TABLE {full_name} {table.create_body}")
        admin.insert_parquet(full_name, parquet_files[name])
        admin.command(f"OPTIMIZE TABLE {full_name} FINAL")
        row_counts[name] = admin.query(f"SELECT count() FROM {full_name}").rows[0][0]
    return row_counts


def load_practice_data(admin: ClickHouse, config: Config) -> None:
    """Replace the practice tables with a small sample of the source, in which joins still match."""
    source, practice = config.server.source_database, config.server.practice_database
    keys = load_practice_keys(config.workload.directory)
    per_million = int(config.workload.practice_fraction * 1_000_000)
    _drop_tables(admin, practice)

    for name in load_base_tables(config.workload.directory):
        original, copy = f"{source}.{name}", f"{practice}.{name}"
        admin.command(f"CREATE TABLE {copy} AS {original}")
        if name in keys:
            keep = f"cityHash64({keys[name]}) % 1000000 < {per_million}"
            admin.command(f"INSERT INTO {copy} SELECT * FROM {original} WHERE {keep}")
        else:  # shares files with the original, so it is instant and needs no space
            admin.command(f"ALTER TABLE {copy} ATTACH PARTITION ALL FROM {original}")
        admin.command(f"OPTIMIZE TABLE {copy} FINAL")


def load_query_history(admin: ClickHouse, config: Config) -> None:
    """Replace the log of past queries, which shows how often each parameter value is used."""
    source = config.server.source_database
    directory = config.workload.directory
    names = {name: f"{source}.{name}" for name in load_base_tables(directory)}

    def fetch_values(sql: str) -> list:
        return [row[0] for row in admin.query(fill_names(sql, names)).rows]

    history = sample_query_history(directory, config.workload.query_history_runs, fetch_values)
    table = f"{source}.{QUERY_HISTORY}"
    admin.command(f"DROP TABLE IF EXISTS {table} SYNC")
    admin.command(
        f"CREATE TABLE {table} (template LowCardinality(String), parameters Map(String, String)) "
        f"ENGINE = MergeTree ORDER BY template"
    )
    rows = [
        (template, {name: str(value) for name, value in binding.items()})
        for template, binding in history
    ]
    admin.insert_rows(table, ("template", "parameters"), rows)


def generate_parquet(config: Config, table_names: list[str]) -> dict[str, Path]:
    """Write one Parquet file per table, reusing files from an earlier run."""
    scale = config.workload.scale_factor
    directory = config.workload.data_directory / config.workload.directory.name / f"scale_{scale:g}"
    paths = {name: directory / f"{name}.parquet" for name in table_names}
    if all(path.exists() for path in paths.values()):
        return paths

    directory.mkdir(parents=True, exist_ok=True)
    generator_file = directory / "generator.duckdb"  # on disk, so large scales fit in memory
    with duckdb.connect(str(generator_file)) as connection:
        connection.execute("INSTALL tpch; LOAD tpch")
        connection.execute(f"CALL dbgen(sf = {scale})")
        for name, path in paths.items():
            unfinished = path.with_suffix(".partial")
            connection.execute(f"COPY {name} TO '{unfinished}' (FORMAT parquet)")
            unfinished.rename(path)
    generator_file.unlink()
    return paths


def _drop_tables(admin: ClickHouse, database: str) -> None:
    """Remove every table, including any left over from a different workload."""
    tables = admin.query(
        "SELECT name FROM system.tables WHERE database = {database:String}", {"database": database}
    )
    for (name,) in tables.rows:
        admin.command(f"DROP TABLE {database}.`{name}` SYNC")
