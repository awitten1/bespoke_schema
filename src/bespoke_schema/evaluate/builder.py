"""Creates structures in the scratch database, and always cleans up afterward.

Keeping only one set of structures at a time isolates each measurement and limits disk use.
"""

from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass

from bespoke_schema.config import ServerConfig
from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.engine.names import fill_names
from bespoke_schema.model.structure import Projection, SkipIndex, Structure, Table

WAIT_FOR_MUTATIONS = {"mutations_sync": 2}


@dataclass(frozen=True)
class Deployment:
    """Structures that currently exist in ClickHouse."""

    table_names: Mapping[str, str]  # placeholder -> real name: lineitem -> source.lineitem
    sizes: Mapping[str, int]  # bytes added by each structure

    def bind(self, sql: str) -> str:
        return fill_names(sql, self.table_names)


class Builder:
    def __init__(
        self, clickhouse: ClickHouse, server: ServerConfig, base_tables: Mapping[str, Table]
    ):
        self._clickhouse = clickhouse
        self._scratch = server.scratch_database
        self._base_tables = base_tables
        self.source_names = {name: f"{server.source_database}.{name}" for name in base_tables}

    def original_sizes(self) -> dict[str, int]:
        return {name: self._size_of(full_name) for name, full_name in self.source_names.items()}

    @contextmanager
    def deployed(self, structures: Iterable[Structure]) -> Iterator[Deployment]:
        """Build the structures, hand them over, then drop them even if something failed."""
        self._drop_everything()
        try:
            yield self._build(list(structures))
        finally:
            self._drop_everything()

    def _build(self, structures: list[Structure]) -> Deployment:
        table_names = dict(self.source_names)
        sizes: dict[str, int] = {}
        add_ons = [s for s in structures if not isinstance(s, Table)]

        for base in sorted({a.host for a in add_ons} & set(self._base_tables)):
            table_names[base] = self._copy_original(base)
        for table in structures:
            if isinstance(table, Table) and table.name not in self._base_tables:
                full_name = self._create_table(table)
                table_names[table.name] = full_name
                if table.replaces:  # queries written for the base table now read this layout
                    table_names[table.replaces] = full_name
                sizes[table.name] = self._size_of(full_name)
        for add_on in add_ons:
            sizes[add_on.name] = self._create_add_on(add_on)
        return Deployment(table_names, sizes)

    def _copy_original(self, base: str) -> str:
        """Make a copy that shares files with the source, so it is instant and needs no space."""
        full_name = f"{self._scratch}.{base}"
        source = self.source_names[base]
        self._clickhouse.command(f"CREATE TABLE {full_name} AS {source}")
        self._clickhouse.command(f"ALTER TABLE {full_name} ATTACH PARTITION ALL FROM {source}")
        return full_name

    def _create_table(self, table: Table) -> str:
        full_name = f"{self._scratch}.{table.name}"
        select = fill_names(table.populate_sql, self.source_names)
        self._clickhouse.command(f"CREATE TABLE {full_name} {table.create_body}")
        self._clickhouse.command(f"INSERT INTO {full_name} {select}")
        self._clickhouse.command(f"OPTIMIZE TABLE {full_name} FINAL")
        return full_name

    def _create_add_on(self, add_on: Projection | SkipIndex) -> int:
        """Add a projection or index to its host. Returns the bytes it added."""
        host = f"{self._scratch}.{add_on.host}"
        size_before = self._size_of(host)
        if isinstance(add_on, Projection):
            add = f"ADD PROJECTION {add_on.name} ({add_on.definition})"
            fill = f"MATERIALIZE PROJECTION {add_on.name}"
        else:
            add = f"ADD INDEX {add_on.name} {add_on.definition}"
            fill = f"MATERIALIZE INDEX {add_on.name}"
        self._clickhouse.command(f"ALTER TABLE {host} {add}", WAIT_FOR_MUTATIONS)
        self._clickhouse.command(f"ALTER TABLE {host} {fill}", WAIT_FOR_MUTATIONS)
        return self._size_of(host) - size_before

    def _size_of(self, full_name: str) -> int:
        database, table = full_name.split(".")
        result = self._clickhouse.query(
            "SELECT sum(bytes_on_disk) FROM system.parts "
            "WHERE active AND database = {database:String} AND table = {table:String}",
            {"database": database, "table": table},
        )
        return int(result.rows[0][0])

    def _drop_everything(self) -> None:
        tables = self._clickhouse.query(
            "SELECT name FROM system.tables WHERE database = {database:String}",
            {"database": self._scratch},
        )
        for (name,) in tables.rows:
            self._clickhouse.command(f"DROP TABLE IF EXISTS {self._scratch}.`{name}` SYNC")
