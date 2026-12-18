"""Catches malformed proposals before any SQL runs.

Messages say how to fix the problem, because a language model will read them.
"""

import re
from collections.abc import Mapping

from bespoke_schema.engine.names import query_parameters, referenced_tables
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.results import Design
from bespoke_schema.model.structure import Structure, Table
from bespoke_schema.model.workload import Workload

VALID_NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")
PLAIN_MERGE_TREE = re.compile(r"\bENGINE\s*=\s*MergeTree\b", re.IGNORECASE)


def find_problems(
    proposal: Proposal,
    workload: Workload,
    earlier: Mapping[str, Structure],
    private_databases: tuple[str, ...],
) -> list[str]:
    """List everything wrong with a proposal. An empty list means it can be evaluated.

    `earlier` holds structures from previous rounds, which new ones may build on.
    """
    problems = _name_problems(proposal, workload, earlier)
    known = {**workload.base_tables, **earlier, **{s.name: s for s in proposal.structures}}

    for structure in proposal.structures:
        if isinstance(structure, Table):
            problems += _table_problems(structure, workload)
        elif not isinstance(known.get(structure.host), Table):
            problems.append(
                f"{structure.name}: host '{structure.host}' is not a known table. "
                f"Use a base table, or a table from this or an earlier proposal."
            )
    for option in proposal.options:
        problems += _option_problems(option, workload, known)
    for design in proposal.designs:
        problems += _design_problems(design, workload, known)
    for label, sql in _all_sql(proposal):
        for database in private_databases:
            if re.search(rf"\b{database}\s*\.", sql):
                problems.append(f"{label}: write {{{{table}}}} instead of '{database}.table'.")
    return problems + _unused_table_problems(proposal)


def _name_problems(
    proposal: Proposal, workload: Workload, earlier: Mapping[str, Structure]
) -> list[str]:
    problems = []
    taken = {*workload.base_tables, *earlier}
    for structure in proposal.structures:
        if not VALID_NAME.fullmatch(structure.name):
            problems.append(
                f"'{structure.name}' is not a valid name. Use lowercase letters, digits and "
                f"underscores, starting with a letter."
            )
        if structure.name in taken:
            problems.append(f"The name '{structure.name}' is already used. Choose a new one.")
        taken.add(structure.name)
    return problems


def _table_problems(table: Table, workload: Workload) -> list[str]:
    problems = []
    if not PLAIN_MERGE_TREE.search(table.create_body):
        problems.append(
            f"{table.name}: create_body must use ENGINE = MergeTree. The data never changes, so "
            f"variants that merge rows in the background are not needed."
        )
    unknown = referenced_tables(table.populate_sql) - set(workload.base_tables)
    if unknown:
        problems.append(
            f"{table.name}: populate_sql may only read base tables, not {_list(unknown)}."
        )
    if query_parameters(table.populate_sql):
        problems.append(f"{table.name}: populate_sql cannot use query parameters.")
    return problems


def _option_problems(
    option: QueryOption, workload: Workload, known: Mapping[str, Structure]
) -> list[str]:
    template = workload.templates.get(option.template)
    if template is None:
        return [
            f"Query for '{option.template}': no such template. "
            f"Templates are {sorted(workload.templates)}."
        ]

    label = _label(option)
    problems = []
    if missing := option.requires - set(known):
        problems.append(f"{label}: uses unknown structures {_list(missing)}.")

    tables_read = referenced_tables(option.sql)
    if not_tables := {n for n in tables_read if n in known and not isinstance(known[n], Table)}:
        problems.append(
            f"{label}: reads {_list(not_tables)}, but ClickHouse uses projections and indexes "
            f"automatically. Read the host table instead."
        )
    if undeclared := tables_read - set(workload.base_tables) - option.requires:
        problems.append(f"{label}: reads {_list(undeclared)} but does not list them in requires.")

    if re.search(r"\bSETTINGS\b", option.sql, re.IGNORECASE):
        problems.append(f"{label}: remove SETTINGS. Every query runs with the same settings.")

    if extra := query_parameters(option.sql) - query_parameters(template.sql):
        problems.append(
            f"{label}: uses unknown parameters {_list(extra)}. "
            f"Available: {_list(query_parameters(template.sql))}."
        )
    return problems


def _design_problems(
    design: Design, workload: Workload, known: Mapping[str, Structure]
) -> list[str]:
    label = f"The {design.storage_limit:g}x design"
    if missing := design.structures - set(known):
        return [f"{label}: lists unknown structures {_list(missing)}."]

    problems = []
    read = frozenset().union(*(referenced_tables(o.sql) for o in design.options.values()))
    if absent := (read & set(known)) - design.structures:
        problems.append(f"{label}: its queries read {_list(absent)}. Add them to its structures.")
    for name in sorted(design.structures - set(workload.base_tables)):
        structure = known[name]
        if isinstance(structure, Table):
            if name not in read:
                problems.append(f"{label}: pays for {name}, but none of its queries read it.")
        elif structure.host not in design.structures:
            problems.append(f"{label}: includes {name}, but not its host {structure.host}.")
    return problems


def _unused_table_problems(proposal: Proposal) -> list[str]:
    """ClickHouse never uses a new table on its own, so some option has to read it."""
    read = frozenset().union(*(referenced_tables(option.sql) for option in proposal.options))
    return [
        f"{table.name}: no option reads this table. Add a rewritten query that uses it."
        for table in proposal.structures
        if isinstance(table, Table) and table.name not in read
    ]


def _all_sql(proposal: Proposal) -> list[tuple[str, str]]:
    sql = [(_label(option), option.sql) for option in proposal.options]
    for structure in proposal.structures:
        if isinstance(structure, Table):
            sql.append((structure.name, structure.populate_sql))
        else:
            sql.append((structure.name, structure.definition))
    return sql


def _label(option: QueryOption) -> str:
    tables = _list(referenced_tables(option.sql)) or "no tables"
    return f"Query for '{option.template}' that reads {tables}"


def _list(names: frozenset[str]) -> str:
    return ", ".join(sorted(names))
