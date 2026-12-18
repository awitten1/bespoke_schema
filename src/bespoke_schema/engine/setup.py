"""Creates the databases and the restricted users. Safe to run repeatedly."""

from importlib.resources import files

from bespoke_schema.config import ServerConfig, password_for
from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.engine.names import fill_names


def create_databases_and_users(admin: ClickHouse, server: ServerConfig) -> None:
    for database in server.databases:
        admin.command(f"CREATE DATABASE IF NOT EXISTS {database}")

    script = files("bespoke_schema.engine").joinpath("users.sql").read_text()
    script = fill_names(
        script,
        {
            "source": server.source_database,
            "scratch": server.scratch_database,
            "practice": server.practice_database,
            "builder_password": password_for("builder"),
            "explorer_password": password_for("explorer"),
        },
    )
    for statement in split_statements(script):
        admin.command(statement)


def split_statements(script: str) -> list[str]:
    """Split a simple SQL script on semicolons, ignoring `--` comment lines."""
    lines = [line for line in script.splitlines() if not line.lstrip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]
