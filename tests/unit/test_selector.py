"""The solver is compared with brute force, which is slow but obviously correct."""

import random
from itertools import combinations, product

import pytest
from examples import WORKLOAD, measured, view

from bespoke_schema.model.results import Pool
from bespoke_schema.model.structure import SkipIndex, Table
from bespoke_schema.optimize.selector import fastest_design

KIB = 1024


def make_pool(structures, sizes_kib, options) -> Pool:
    structures = {**WORKLOAD.base_tables, **{s.name: s for s in structures}}
    sizes = {name: sizes_kib[name] * KIB for name in structures}
    return Pool(structures, sizes, tuple(options))


def random_pool(seed: int) -> Pool:
    rng = random.Random(seed)
    structures = [
        view("v1"),
        view("v2"),
        view("v3"),
        view("v4"),
        SkipIndex("i", "sales", "x TYPE minmax"),
        SkipIndex("j", "v1", "x TYPE minmax"),
    ]
    names = ["sales", "products", *(s.name for s in structures)]
    options = [measured("totals", 100, "sales"), measured("brands", 100, "sales", "products")]
    for _ in range(8):
        requires = rng.sample(names, rng.randint(1, 2))
        options.append(measured(rng.choice(["totals", "brands"]), rng.randint(1, 99), *requires))
    return make_pool(structures, {name: rng.randint(1, 50) for name in names}, options)


def brute_force(pool: Pool, limit: int) -> tuple[float, int] | None:
    """Try every set of structures and every pair of options."""
    best = None
    names = list(pool.structures)
    for count in range(len(names) + 1):
        for kept in map(set, combinations(names, count)):
            size = sum(pool.sizes[name] for name in kept)
            if size > limit or not is_valid(pool, kept):
                continue
            usable = [
                [m for m in pool.options if m.option.template == t and m.option.requires <= kept]
                for t in WORKLOAD.templates
            ]
            for chosen in product(*usable):
                score = (sum(m.latency.milliseconds for m in chosen), size)
                best = min(best, score) if best else score
    return best


def is_valid(pool: Pool, kept: set[str]) -> bool:
    structures = [pool.structures[name] for name in kept]
    hosts = {s.host for s in structures if not isinstance(s, Table)}
    return set(WORKLOAD.base_tables) <= kept and hosts <= kept


@pytest.mark.parametrize("seed", range(25))
def test_matches_brute_force(seed):
    pool = random_pool(seed)
    for limit in (20 * KIB, 60 * KIB, 120 * KIB, 400 * KIB):
        design = fastest_design(pool, WORKLOAD, limit)
        found = (design.time_ms, design.storage_bytes) if design else None
        assert found == brute_force(pool, limit)


def test_weights_change_which_query_matters():
    from dataclasses import replace

    options = [
        measured("totals", 100, "sales"),
        measured("brands", 100, "sales", "products"),
        measured("totals", 10, "v1"),
        measured("brands", 50, "v2"),
    ]
    sizes = {"sales": 10, "products": 10, "v1": 10, "v2": 10}
    pool = make_pool([view("v1"), view("v2")], sizes, options)
    assert "v1" in fastest_design(pool, WORKLOAD, 30 * KIB).structures

    heavy = replace(WORKLOAD.templates["brands"], weight=10.0)
    weighted = replace(WORKLOAD, templates={**WORKLOAD.templates, "brands": heavy})
    assert "v2" in fastest_design(pool, weighted, 30 * KIB).structures


def test_base_tables_are_never_dropped():
    """Even when every query can be answered without them."""
    options = [measured("totals", 1, "v1"), measured("brands", 1, "v1")]
    pool = make_pool([view("v1")], {"sales": 10, "products": 10, "v1": 1}, options)
    design = fastest_design(pool, WORKLOAD, 100 * KIB)
    assert design.structures == {"sales", "products", "v1"}
    assert design.storage_bytes == 21 * KIB


def test_a_shared_table_is_paid_for_once():
    options = [
        measured("totals", 100, "sales"),
        measured("brands", 100, "sales"),
        measured("totals", 10, "shared"),
        measured("brands", 10, "shared"),
        measured("totals", 9, "v1"),
        measured("brands", 9, "v2"),
    ]
    sizes = {"sales": 10, "products": 10, "shared": 8, "v1": 8, "v2": 8}
    pool = make_pool([view("shared"), view("v1"), view("v2")], sizes, options)
    tight = fastest_design(pool, WORKLOAD, 28 * KIB)
    assert tight.structures == {"sales", "products", "shared"} and tight.time_ms == 20
