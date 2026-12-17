"""Finds the fastest design that fits a storage limit, using a small integer program.

Candidates were measured separately, so the predicted time ignores interactions between them.
The search corrects for this by building and measuring the complete design afterward.
"""

import math
from collections.abc import Iterable, Mapping

from ortools.sat.python import cp_model

from bespoke_schema.model.results import Design, MeasuredOption, Pool
from bespoke_schema.model.structure import Table
from bespoke_schema.model.workload import Workload

# The solver needs whole numbers, so time is in microseconds and storage in KiB.
MICROSECONDS_PER_MILLISECOND = 1000
BYTES_PER_KIB = 1024


def fastest_design(pool: Pool, workload: Workload, storage_limit_bytes: float) -> Design | None:
    """Return the fastest design within the limit, or None if nothing fits."""
    model = cp_model.CpModel()
    keep = {name: model.new_bool_var(name) for name in pool.sizes}
    choose = [model.new_bool_var(f"option_{i}") for i in range(len(pool.options))]

    # Each template is answered by exactly one option, whose structures must all be kept.
    for template in workload.templates:
        model.add_exactly_one(
            chosen
            for chosen, measured in zip(choose, pool.options, strict=True)
            if measured.option.template == template
        )
    for chosen, measured in zip(choose, pool.options, strict=True):
        for name in measured.option.requires:
            model.add_implication(chosen, keep[name])

    # Each base table has exactly one layout. Projections and indexes need their host table.
    for base in workload.base_tables:
        layouts = [name for name in keep if _is_layout_of(pool, name, base)]
        model.add_exactly_one(keep[name] for name in layouts)
    for name, kept in keep.items():
        structure = pool.structures[name]
        if not isinstance(structure, Table):
            model.add_implication(kept, keep[structure.host])

    size_kib = {name: math.ceil(size / BYTES_PER_KIB) for name, size in pool.sizes.items()}
    storage = sum(size_kib[name] * kept for name, kept in keep.items())
    model.add(storage <= int(storage_limit_bytes / BYTES_PER_KIB))

    times = [_weighted_microseconds(measured, workload) for measured in pool.options]
    time = sum(t * chosen for t, chosen in zip(times, choose, strict=True))
    # Scaling time by more than the largest possible storage makes storage a pure tie-breaker.
    model.minimize(time * (sum(size_kib.values()) + 1) + storage)

    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1  # keeps results reproducible
    if solver.solve(model) != cp_model.OPTIMAL:
        return None
    return _read_design(pool, workload, solver, keep, choose)


def _read_design(
    pool: Pool,
    workload: Workload,
    solver: cp_model.CpSolver,
    keep: Mapping[str, cp_model.IntVar],
    choose: list[cp_model.IntVar],
) -> Design:
    return make_design(
        structures=[name for name, variable in keep.items() if solver.value(variable)],
        options=[m for m, v in zip(pool.options, choose, strict=True) if solver.value(v)],
        pool=pool,
        workload=workload,
    )


def original_design(original: Pool, workload: Workload) -> Design:
    """The untouched tables and queries, which every other design is compared with."""
    return make_design(workload.base_tables, original.options, original, workload)


def make_design(
    structures: Iterable[str], options: Iterable[MeasuredOption], pool: Pool, workload: Workload
) -> Design:
    structures, options = frozenset(structures), tuple(options)
    return Design(
        structures=structures,
        options={measured.option.template: measured.option for measured in options},
        storage_bytes=sum(pool.sizes[name] for name in structures),
        time_ms=sum(
            workload.templates[m.option.template].weight * m.latency.milliseconds for m in options
        ),
    )


def _is_layout_of(pool: Pool, name: str, base: str) -> bool:
    structure = pool.structures[name]
    return isinstance(structure, Table) and structure.replaces == base


def _weighted_microseconds(measured: MeasuredOption, workload: Workload) -> int:
    weight = workload.templates[measured.option.template].weight
    return round(weight * measured.latency.milliseconds * MICROSECONDS_PER_MILLISECOND)
