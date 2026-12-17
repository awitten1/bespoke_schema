"""The two kinds of placeholder used in SQL.

`{{lineitem}}`     a table name, filled in here before the query is sent
`{start:Date}`  a query parameter, filled in by ClickHouse itself
"""

import re
from collections.abc import Mapping

TABLE_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")
QUERY_PARAMETER = re.compile(r"(?<!\{)\{\s*(\w+)\s*:[^{}]+\}")


def referenced_tables(sql: str) -> frozenset[str]:
    return frozenset(TABLE_PLACEHOLDER.findall(sql))


def query_parameters(sql: str) -> frozenset[str]:
    return frozenset(QUERY_PARAMETER.findall(sql))


def fill_names(sql: str, names: Mapping[str, str]) -> str:
    """Replace each `{{name}}`. Raises KeyError if a name is unknown."""
    return TABLE_PLACEHOLDER.sub(lambda match: names[match.group(1)], sql)
