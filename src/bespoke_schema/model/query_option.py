"""Query options: the different ways to answer a query template."""

from dataclasses import dataclass


@dataclass(frozen=True)
class QueryOption:
    """One SQL query that answers a template, and the structures it was designed to use."""

    template: str
    sql: str
    requires: frozenset[str]
