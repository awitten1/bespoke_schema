"""Reads a workload directory: table layouts, query templates and parameter samplers."""

import tomllib
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from bespoke_schema.config import SampleCounts
from bespoke_schema.engine.names import query_parameters
from bespoke_schema.model.structure import Table
from bespoke_schema.model.workload import Binding, Template, Workload
from bespoke_schema.workload.sampler import (
    Choice,
    DateChoice,
    DateRange,
    IntRange,
    RowChoice,
    Sampler,
    UniformInt,
    sample_independently,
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


def sample_query_history(
    directory: Path, total_runs: int, fetch_values: FetchValues
) -> list[tuple[str, Binding]]:
    """Make up past runs of each template, as (template name, parameter values).

    Values are drawn the same way as the splits but independently, so they show which values are
    common without showing which ones are in the test split.
    """
    settings = tomllib.loads((directory / "workload.toml").read_text())
    total_weight = sum(entry["weight"] for entry in settings["templates"].values())
    history = []
    for name, entry in settings["templates"].items():
        samplers = [make_sampler(parameter, fetch_values) for parameter in entry["parameters"]]
        runs = round(total_runs * entry["weight"] / total_weight)
        seed = f"{settings['seed']}-{name}-history"
        history += [(name, binding) for binding in sample_independently(samplers, runs, seed)]
    return history


def load_base_tables(directory: Path) -> dict[str, Table]:
    return {
        path.stem: Table(name=path.stem, create_body=path.read_text(), populate_sql="")
        for path in sorted((directory / "schema").glob("*.sql"))
    }


def load_practice_keys(directory: Path) -> dict[str, str]:
    """For each table to shrink in the practice database, the column that decides what to keep."""
    return tomllib.loads((directory / "workload.toml").read_text())["practice_keys"]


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
        case "date":
            return DateChoice(**settings)
        case "values_from_query":
            return Choice(name=settings["name"], values=tuple(fetch_values(settings["sql"])))
        case "rows_from_query":  # the query returns one tuple per row
            rows = tuple(tuple(row) for row in fetch_values(settings["sql"]))
            return RowChoice(names=tuple(settings["names"]), rows=rows)
        case unknown:
            raise ValueError(f"Unknown sampler '{unknown}'")
