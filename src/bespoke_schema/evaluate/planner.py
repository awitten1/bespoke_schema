"""Decides what to measure for a proposal.

Proposers list rewritten queries. Some structures also speed up queries nobody rewrote, so this
module adds those options, then groups everything that can share one build.
"""

from collections.abc import Iterable, Mapping

from bespoke_schema.engine.names import referenced_tables
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.structure import Projection, SkipIndex, Structure, Table, with_hosts
from bespoke_schema.model.workload import Workload


def options_to_measure(
    proposal: Proposal,
    workload: Workload,
    known: Mapping[str, Structure],
    earlier_options: Iterable[QueryOption],
) -> list[QueryOption]:
    candidates = list(proposal.options)
    for structure in proposal.structures:
        if isinstance(structure, Table):
            continue  # only queries written for a new table can use it
        if structure.host in workload.base_tables:
            candidates += _original_queries(structure, workload)
        else:
            candidates += _queries_reading_host(structure, [*earlier_options, *proposal.options])
    return list(dict.fromkeys(candidates))  # drop duplicates, keep order


def _original_queries(add_on: Projection | SkipIndex, workload: Workload) -> list[QueryOption]:
    """A projection or index on a base table may speed up the original SQL."""
    return [
        QueryOption(template.name, template.sql, frozenset({add_on.name}))
        for template in workload.templates.values()
        if add_on.host in referenced_tables(template.sql)
    ]


def _queries_reading_host(
    add_on: Projection | SkipIndex, options: list[QueryOption]
) -> list[QueryOption]:
    """A projection or index on a new table may speed up queries that already read that table."""
    return [
        QueryOption(option.template, option.sql, option.requires | {add_on.name})
        for option in options
        if add_on.host in referenced_tables(option.sql) and add_on.name not in option.requires
    ]


def group_by_build(
    options: Iterable[QueryOption], known: Mapping[str, Structure]
) -> dict[frozenset[str], list[QueryOption]]:
    """Group options that need exactly the same structures to exist."""
    groups: dict[frozenset[str], list[QueryOption]] = {}
    for option in options:
        groups.setdefault(with_hosts(option.requires, known), []).append(option)
    return groups
