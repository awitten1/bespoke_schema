"""Workloads: base tables plus weighted, parameterized query templates."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from bespoke_schema.model.structure import Table

Split = Literal["train", "check", "test", "practice"]
Binding = Mapping[str, Any]  # one value for each parameter of a template


@dataclass(frozen=True)
class Template:
    name: str
    sql: str
    weight: float
    bindings: Mapping[Split, tuple[Binding, ...]]


@dataclass(frozen=True)
class Workload:
    base_tables: Mapping[str, Table]  # the original tables, keyed by name
    templates: Mapping[str, Template]
