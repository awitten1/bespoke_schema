"""A thin wrapper around the ClickHouse client that returns our own small result type."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import clickhouse_connect
from clickhouse_connect.driver.exceptions import DatabaseError

from bespoke_schema.config import ServerConfig, password_for

# Building a large table can take a long time, so the connection must outlast it.
CONNECTION_TIMEOUT_SECONDS = 3600
SESSION_TIMEOUT_SECONDS = 3600  # the longest ClickHouse allows by default
TIMEOUT_ERROR_CODE = "Code: 159"


class EngineError(Exception):
    """ClickHouse refused or failed to run a statement."""


class QueryTimeout(EngineError):
    """A query ran longer than its time limit."""


@dataclass(frozen=True)
class QueryResult:
    columns: tuple[str, ...]
    rows: list[tuple]
    milliseconds: float  # measured by the server, so it excludes network time
    rows_read: int
    bytes_read: int


class ClickHouse:
    def __init__(
        self,
        server: ServerConfig,
        user: str,
        database: str | None = None,
        settings: Mapping[str, Any] | None = None,
        keep_session: bool = False,
    ):
        """`database` is where table names without a database are looked up.

        `keep_session` makes ClickHouse remember session state, such as hypothetical indexes,
        from one query to the next.
        """
        session = {"session_timeout": SESSION_TIMEOUT_SECONDS} if keep_session else {}
        self._client = clickhouse_connect.get_client(
            host=server.host,
            port=server.port,
            username=user,
            password=password_for(user),
            database=database,
            session_id=str(uuid4()) if keep_session else None,
            settings={**(settings or {}), **session},
            send_receive_timeout=CONNECTION_TIMEOUT_SECONDS,
            autogenerate_session_id=False,
        )

    @property
    def version(self) -> str:
        return self._client.server_version

    def query(
        self,
        sql: str,
        parameters: Mapping[str, Any] | None = None,
        settings: Mapping[str, Any] | None = None,
    ) -> QueryResult:
        try:
            result = self._client.query(
                sql, parameters=dict(parameters or {}), settings=dict(settings or {})
            )
        except DatabaseError as error:
            raise _translate(error) from error
        if "elapsed_ns" not in result.summary:  # a statement with no result, such as CREATE
            return QueryResult(columns=(), rows=[], milliseconds=0, rows_read=0, bytes_read=0)
        return QueryResult(
            columns=tuple(result.column_names),
            rows=[tuple(row) for row in result.result_rows],
            milliseconds=int(result.summary["elapsed_ns"]) / 1e6,
            rows_read=int(result.summary["read_rows"]),
            bytes_read=int(result.summary["read_bytes"]),
        )

    def command(self, sql: str, settings: Mapping[str, Any] | None = None) -> None:
        try:
            self._client.command(sql, settings=dict(settings or {}))
        except DatabaseError as error:
            raise _translate(error) from error

    def insert_rows(self, table: str, columns: Sequence[str], rows: Sequence[Sequence]) -> None:
        self._client.insert(table, rows, column_names=columns)

    def insert_parquet(self, table: str, path: Path) -> None:
        with path.open("rb") as file:
            self._client.raw_insert(table, insert_block=file, fmt="Parquet")


def _translate(error: DatabaseError) -> EngineError:
    message = str(error)
    return QueryTimeout(message) if TIMEOUT_ERROR_CODE in message else EngineError(message)
