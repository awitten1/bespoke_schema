"""Generated SQL runs as these users, so their limits are a safety boundary."""

from dataclasses import replace

import pytest

from bespoke_schema.engine.client import ClickHouse, EngineError
from bespoke_schema.engine.logs import wipe_logs
from bespoke_schema.engine.setup import create_databases_and_users
from bespoke_schema.evaluate.setup import create_explorer

pytestmark = pytest.mark.integration

ENDLESS_TABLES = {"numbers", "numbers_mt", "zeros", "zeros_mt", "primes"}
# These need features we do not use: a cluster, an external model library and debugging functions.
UNAVAILABLE_TABLES = {"distributed_ddl_queue", "models", "symbols"}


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
        "SELECT last_error_message FROM system.errors",
        "TRUNCATE TABLE system.query_log",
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
    other = replace(
        config.server,
        source_database="test_other",
        scratch_database="test_other_2",
        practice_database="test_other_3",
    )
    create_databases_and_users(admin, other)
    try:
        explorer = ClickHouse(config.server, user="explorer")
        assert explorer.query("SELECT count() FROM test_source.lineitem").rows[0][0] > 0
    finally:
        for database in other.databases:
            admin.command(f"DROP DATABASE {database} SYNC")
            for user in ("builder", "explorer"):
                admin.command(f"REVOKE ALL ON {database}.* FROM {user}")


def test_after_a_wipe_no_system_table_reveals_earlier_work(admin, config):
    """Leave traces as `builder`, then search every system table `explorer` can read for them."""
    builder = ClickHouse(config.server, user="builder")
    table = "test_scratch.zqmarker"
    builder.command(f"CREATE TABLE {table} (x String) ENGINE = MergeTree ORDER BY x")
    builder.command(f"INSERT INTO {table} SELECT 'zqmarker'")
    builder.query(f"SELECT * FROM {table} WHERE x = {{x:String}}", {"x": "zqmarker"})
    with pytest.raises(EngineError):
        builder.query("SELECT zqmarker")
    builder.command(f"DROP TABLE {table} SYNC")
    wipe_logs(admin)
    admin.command("SYSTEM FLUSH LOGS")  # in case something was written late

    explorer = create_explorer(config)
    names = admin.query("SELECT name FROM system.tables WHERE database = 'system'").rows
    unreadable, leaks = set(), set()
    for (name,) in names:
        if name in ENDLESS_TABLES:
            continue
        # The marker is split so that this search does not find itself.
        search = f"""
            SELECT count() FROM (SELECT toString(tuple(*)) AS row FROM system.{name})
            WHERE position(row, concat('zq', 'marker')) > 0"""
        try:
            if explorer.query(search).rows[0][0]:
                leaks.add(name)
        except EngineError:
            unreadable.add(name)
    assert leaks == set()
    assert unreadable <= {"errors"} | UNAVAILABLE_TABLES
