"""A tiny workload and shortcuts for building pools by hand."""

from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.results import Latency, MeasuredOption
from bespoke_schema.model.structure import Table
from bespoke_schema.model.workload import Template, Workload

BODY = "(x UInt8) ENGINE = MergeTree ORDER BY x"


def template(name: str, sql: str, weight: float = 1.0) -> Template:
    return Template(name, sql, weight, {"train": (), "check": (), "test": ()})


WORKLOAD = Workload(
    base_tables={name: Table(name, BODY, "", replaces=name) for name in ("sales", "products")},
    templates={
        "totals": template("totals", "SELECT sum(x) FROM {{sales}} WHERE x = {x:UInt8}"),
        "brands": template(
            "brands", "SELECT count() FROM {{sales}} JOIN {{products}} USING x WHERE x = {x:UInt8}"
        ),
    },
)


def option(template_name: str, *requires: str, sql: str = "SELECT 1") -> QueryOption:
    return QueryOption(template_name, sql, frozenset(requires))


def measured(template_name: str, milliseconds: float, *requires: str) -> MeasuredOption:
    return MeasuredOption(option(template_name, *requires), Latency(milliseconds, 0, 0))


def view(name: str) -> Table:
    return Table(name, BODY, "SELECT x FROM {{sales}}")


def layout(name: str, replaces: str) -> Table:
    return Table(name, BODY, f"SELECT * FROM {{{{{replaces}}}}}", replaces=replaces)
