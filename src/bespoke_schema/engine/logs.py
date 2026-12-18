"""Clears ClickHouse's own logs, so one run cannot learn from another."""

from bespoke_schema.engine.client import ClickHouse


def wipe_logs(admin: ClickHouse) -> None:
    """Empty every log table in the system database.

    The logs record every query and build. Without this, a language model could look up the designs
    from earlier runs, how fast they were, and the values used to check answers.
    """
    admin.command("SYSTEM FLUSH LOGS")  # entries still in memory would otherwise appear later
    tables = admin.query(
        "SELECT name FROM system.tables WHERE database = 'system' AND engine LIKE '%MergeTree'"
    )
    for (name,) in tables.rows:
        admin.command(f"TRUNCATE TABLE system.{name}")
