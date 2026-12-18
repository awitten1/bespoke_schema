"""Turns what the model sends into a proposal with one design, and explains anything that is wrong.

Everything the model submits is built. Its rewritten queries, at most one per template, replace the
original ones, and templates without one keep their original query.
"""

from collections.abc import Mapping
from typing import Any

from bespoke_schema.engine.names import referenced_tables
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.results import Design
from bespoke_schema.model.structure import Projection, SkipIndex, Table
from bespoke_schema.model.workload import Template, Workload


def read_submission(
    content: Mapping[str, Any], workload: Workload, storage_limit: float
) -> tuple[Proposal, list[str]]:
    """Returns the proposal and a list of problems. Use the proposal only if there are none."""
    problems: list[str] = []
    rewritten: dict[str, QueryOption] = {}
    for entry in content["queries"]:
        if entry["template"] in rewritten:
            problems.append(f"There are two queries for '{entry['template']}'. Choose one.")
        rewritten[entry["template"]] = _query_option(entry["template"], entry["sql"])

    structures = (
        *(Table(**table) for table in content["tables"]),
        *(Projection(**projection) for projection in content["projections"]),
        *(SkipIndex(**index) for index in content["skip_indexes"]),
    )
    design = Design(
        structures=frozenset({*workload.base_tables, *(s.name for s in structures)}),
        options={
            name: rewritten.get(name) or original_query(template)
            for name, template in workload.templates.items()
        },
        storage_limit=storage_limit,
    )
    proposal = Proposal(
        structures=structures,
        options=tuple(rewritten.values()),
        rationale=content.get("rationale", ""),
        designs=(design,),
    )
    return proposal, problems


def original_query(template: Template) -> QueryOption:
    return _query_option(template.name, template.sql)


def _query_option(template: str, sql: str) -> QueryOption:
    return QueryOption(template, sql, requires=referenced_tables(sql))
