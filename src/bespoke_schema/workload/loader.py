"""Reads a workload directory: table layouts, query templates and parameter samplers."""

import tomllib
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from bespoke_schema.config import SampleCounts
from bespoke_schema.engine.names import query_parameters
from bespoke_schema.model.structure import Table
from bespoke_schema.model.workload import Template, Workload
from bespoke_schema.workload.sampler import (
    Choice,
    DateRange,
    IntRange,
    Sampler,
    UniformInt,
    sample_splits,
)

# Runs a query such as "SELECT DISTINCT c_mktsegment FROM {{customer}}" and returns its column.
FetchValues = Callable[[str], list[Any]]


def load_workload(directory: Path, samples: SampleCounts, fetch_values: FetchValues) -> Workload:
    settings = tomllib.loads((directory / "workload.toml").read_text())
    templates = {
        name: _load_template(directory, name, entry, samples, settings["seed"], fetch_values)
        for name, entry in settings["templates"].items()
    }
    return Workload(base_tables=load_base_tables(directory), templates=templates)


def load_base_tables(directory: Path) -> dict[str, Table]:
    """Original layouts are ordinary `Table`s that replace themselves."""
    return {
        path.stem: Table(
            name=path.stem, create_body=path.read_text(), populate_sql="", replaces=path.stem
        )
        for path in sorted((directory / "schema").glob("*.sql"))
    }


def _load_template(
    directory: Path,
    name: str,
    entry: dict[str, Any],
    samples: SampleCounts,
    seed: int,
    fetch_values: FetchValues,
) -> Template:
    sql = (directory / "templates" / f"{name}.sql").read_text()
    samplers = [make_sampler(parameter, fetch_values) for parameter in entry["parameters"]]
    bindings = sample_splits(samplers, asdict(samples), seed=f"{seed}-{name}")

    sampled = frozenset(bindings["train"][0])
    if sampled != query_parameters(sql):
        raise ValueError(
            f"Template '{name}' uses parameters {sorted(query_parameters(sql))}, "
            f"but workload.toml samples {sorted(sampled)}"
        )
    return Template(name=name, sql=sql, weight=float(entry["weight"]), bindings=bindings)


def make_sampler(entry: dict[str, Any], fetch_values: FetchValues) -> Sampler:
    settings = {key: value for key, value in entry.items() if key != "sampler"}
    match entry["sampler"]:
        case "uniform_int":
            return UniformInt(**settings)
        case "int_range":
            return IntRange(**settings | {"names": tuple(settings["names"])})
        case "date_range":
            return DateRange(**settings | {"names": tuple(settings["names"])})
        case "values_from_query":
            return Choice(name=settings["name"], values=tuple(fetch_values(settings["sql"])))
        case unknown:
            raise ValueError(f"Unknown sampler '{unknown}'")
