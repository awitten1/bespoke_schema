"""Structures: the things in a design that take up storage."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Table:
    """A new layout of a base table, or a materialized view.

    Data types, codecs, partitioning and index granularity are all part of `create_body`.
    """

    name: str
    create_body: str  # "(day Date, total UInt64) ENGINE = MergeTree ORDER BY day"
    populate_sql: str  # "SELECT ... FROM {{lineitem}} ..."
    replaces: str | None = None  # the base table this is a layout of; None for a view


@dataclass(frozen=True)
class Projection:
    """An alternative copy or summary of a table, which ClickHouse uses automatically."""

    name: str
    host: str  # the table it belongs to
    definition: str  # "SELECT l_shipdate, sum(l_quantity) GROUP BY l_shipdate"


@dataclass(frozen=True)
class SkipIndex:
    """A small index that lets ClickHouse skip blocks of rows."""

    name: str
    host: str
    definition: str  # "l_shipmode TYPE set(10) GRANULARITY 4"


Structure = Table | Projection | SkipIndex


def with_hosts(names: Iterable[str], known: Mapping[str, Structure]) -> frozenset[str]:
    """Add the host table of every projection and skip index in `names`."""
    names = frozenset(names)
    hosts = {known[name].host for name in names if not isinstance(known[name], Table)}
    return names | hosts


def base_table_of(structure: Structure, known: Mapping[str, Structure]) -> str | None:
    """The base table whose queries this structure can speed up unchanged, if any."""
    table = structure if isinstance(structure, Table) else known[structure.host]
    return table.replaces
