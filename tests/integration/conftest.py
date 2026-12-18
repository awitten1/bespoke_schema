"""Integration tests run on tiny data in their own databases, so they never touch real results."""

from dataclasses import replace
from pathlib import Path

import pytest

from bespoke_schema.config import load_config
from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.engine.setup import create_databases_and_users
from bespoke_schema.evaluate.setup import create_evaluator
from bespoke_schema.workload.data_loader import (
    load_practice_data,
    load_query_history,
    load_source_data,
)


@pytest.fixture(scope="session")
def config(tmp_path_factory):
    config = load_config(Path("configs/dev.toml"))
    return replace(
        config,
        server=replace(
            config.server,
            source_database="test_source",
            scratch_database="test_scratch",
            practice_database="test_practice",
        ),
        workload=replace(
            config.workload,
            scale_factor=0.01,
            data_directory=tmp_path_factory.mktemp("data"),
            practice_fraction=0.2,
        ),
        measurement=replace(config.measurement, repeats=1),
    )


@pytest.fixture(scope="session")
def admin(config):
    try:
        admin = ClickHouse(config.server, user="admin")
    except Exception as error:
        pytest.skip(f"ClickHouse is not running (docker compose up -d --wait): {error}")
    create_databases_and_users(admin, config.server)
    load_source_data(admin, config)
    load_practice_data(admin, config)
    load_query_history(admin, config)
    yield admin
    for database in config.server.databases:
        admin.command(f"DROP DATABASE {database} SYNC")
        for user in ("builder", "explorer"):
            admin.command(f"REVOKE ALL ON {database}.* FROM {user}")


@pytest.fixture(scope="session")
def setup(admin, config):
    return create_evaluator(config)


@pytest.fixture
def scratch_tables(admin):
    def list_tables() -> list[tuple]:
        return admin.query("SELECT name FROM system.tables WHERE database = 'test_scratch'").rows

    return list_tables
