"""The storage/time tradeoff curve, and a single number that scores it."""

import math
from collections.abc import Callable, Iterable
from typing import TypeVar

from bespoke_schema.model.results import Design, Pool, VerifiedPoint
from bespoke_schema.model.workload import Workload
from bespoke_schema.optimize.selector import fastest_design

# Designs are compared with the original one. Those using over 3x its storage score nothing.
MAX_STORAGE_RATIO = 3.0

# Smaller predicted gains than this are mostly timing noise, so they are not worth a full build.
MINIMUM_GAIN = 0.02

T = TypeVar("T")


def solve_frontier(pool: Pool, workload: Workload, steps: int = 20) -> list[Design]:
    """Find the fastest design at each of several storage limits."""
    designs = [
        design
        for limit in storage_limits(pool, workload, steps)
        if (design := fastest_design(pool, workload, limit)) is not None
    ]
    return keep_best_tradeoffs(designs)


def storage_limits(pool: Pool, workload: Workload, steps: int) -> list[float]:
    """Evenly spaced limits on a log scale, plus the exact size of the original design."""
    original = sum(pool.sizes[name] for name in workload.base_tables)
    smallest = sum(
        min(
            pool.sizes[name]
            for name, structure in pool.structures.items()
            if getattr(structure, "replaces", None) == base
        )
        for base in workload.base_tables
    )
    growth = (original * MAX_STORAGE_RATIO / smallest) ** (1 / (steps - 1))
    return sorted([*(smallest * growth**step for step in range(steps)), original])


def keep_best_tradeoffs(designs: Iterable[Design]) -> list[Design]:
    """Drop every design that another one beats, or ties, on both storage and time."""
    return _not_dominated(designs, lambda design: (design.storage_bytes, design.time_ms))


def best_points(points: Iterable[VerifiedPoint]) -> list[VerifiedPoint]:
    """The same, for designs that were actually measured. Designs that failed are left out."""
    working = [point for point in points if math.isfinite(point.time_ratio)]
    return _not_dominated(working, lambda point: point.ratios)


def _not_dominated(items: Iterable[T], costs: Callable[[T], tuple[float, float]]) -> list[T]:
    best: list[T] = []
    for item in sorted(items, key=costs):
        if not best or costs(item)[1] < costs(best[-1])[1]:
            best.append(item)
    return best


def most_promising(
    designs: Iterable[Design],
    original: Design,
    known_points: Iterable[tuple[float, float]],
    limit: int,
) -> list[Design]:
    """Choose up to `limit` designs that should raise the score most beyond the known points.

    Designs slower than the original are never chosen, because they cannot raise the score.
    """
    points, remaining, chosen = list(known_points), list(designs), []

    def predicted(design: Design) -> tuple[float, float]:
        return design.storage_bytes / original.storage_bytes, design.time_ms / original.time_ms

    def gain(design: Design) -> float:
        return hypervolume([*points, predicted(design)]) - hypervolume(points)

    while remaining and len(chosen) < limit:
        best = max(remaining, key=gain)
        if gain(best) < MINIMUM_GAIN:
            break
        chosen.append(best)
        points.append(predicted(best))
        remaining.remove(best)
    return chosen


def hypervolume(points: Iterable[tuple[float, float]]) -> float:
    """Score (storage ratio, time ratio) points. Higher is better, and the original scores 0.

    This is the area between the curve and the corner (3x storage, 1x time) on log axes, so
    halving the time is worth the same amount wherever it happens.
    """
    useful = sorted((s, t) for s, t in points if s < MAX_STORAGE_RATIO and t < 1)
    area = 0.0
    best_time = 1.0
    for storage, time in useful:
        if time < best_time:
            width = math.log(MAX_STORAGE_RATIO / storage)
            area += width * math.log(best_time / time)
            best_time = time
    return area
