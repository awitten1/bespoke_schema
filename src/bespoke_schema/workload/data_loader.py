"""Creates the source data: generate TPC-H with DuckDB, then load it into ClickHouse."""

from pathlib import Path

import duckdb

from bespoke_schema.config import Config
from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.workload.loader import load_base_tables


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
