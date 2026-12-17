"""Generated SQL runs as these users, so their limits are a safety boundary."""

from dataclasses import replace

import pytest

from bespoke_schema.engine.client import ClickHouse, EngineError
from bespoke_schema.engine.setup import create_databases_and_users

pytestmark = pytest.mark.integration


def test_explorer_can_ask_about_schema_and_data(admin, config):
    explorer = ClickHouse(config.server, user="explorer")
    assert explorer.query("SELECT count() FROM test_source.lineitem").rows[0][0] > 0
    columns = "SELECT name FROM system.columns WHERE database = 'test_source'"
    assert ("l_shipdate",) in explorer.query(columns).rows


@pytest.mark.parametrize("user", ["builder", "explorer"])
@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO test_source.part SELECT * FROM test_source.part",
        "DROP TABLE test_source.part",
        "SELECT * FROM url('http://127.0.0.1:8123/ping', 'TSV', 'x String')",
        "SELECT * FROM file('/etc/passwd', 'TSV', 'x String')",
        "SELECT query FROM system.query_log",
        "CREATE USER intruder",
    ],
)
def test_restricted_users_cannot_escape(admin, config, user, sql):
    client = ClickHouse(config.server, user=user)
    with pytest.raises(EngineError):
        client.command(sql) if not sql.startswith("SELECT") else client.query(sql)


def test_explorer_cannot_use_scratch_or_raise_its_limits(admin, config):
    explorer = ClickHouse(config.server, user="explorer")
    admin.command("CREATE TABLE test_scratch.secret (x UInt8) ENGINE = MergeTree ORDER BY x")
    try:
        with pytest.raises(EngineError):
            explorer.query("SELECT * FROM test_scratch.secret")
        with pytest.raises(EngineError):
            explorer.query("SELECT 1 SETTINGS max_execution_time = 9999")
    finally:
        admin.command("DROP TABLE test_scratch.secret SYNC")


def test_setting_up_one_workload_keeps_access_to_others(admin, config):
    other = replace(config.server, source_database="test_other", scratch_database="test_other_2")
    create_databases_and_users(admin, other)
    try:
        explorer = ClickHouse(config.server, user="explorer")
        assert explorer.query("SELECT count() FROM test_source.lineitem").rows[0][0] > 0
    finally:
        for database in ("test_other", "test_other_2"):
            admin.command(f"DROP DATABASE {database} SYNC")
            for user in ("builder", "explorer"):
                admin.command(f"REVOKE ALL ON {database}.* FROM {user}")
