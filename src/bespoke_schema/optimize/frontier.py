"""The storage/time tradeoff curve, and a single number that scores it."""

import math
from collections.abc import Callable, Iterable
from typing import TypeVar

from bespoke_schema.model.results import VerifiedPoint

# Designs are compared with the original one. Those using over 3x its storage score nothing.
MAX_STORAGE_RATIO = 3.0

T = TypeVar("T")


def best_points(points: Iterable[VerifiedPoint]) -> list[VerifiedPoint]:
    """Drop every design that another one beats, or ties, on both storage and time.

    Designs that failed are left out too.
    """
    working = [point for point in points if math.isfinite(point.time_ratio)]
    return _not_dominated(working, lambda point: point.ratios)


def _not_dominated(items: Iterable[T], costs: Callable[[T], tuple[float, float]]) -> list[T]:
    best: list[T] = []
    for item in sorted(items, key=costs):
        if not best or costs(item)[1] < costs(best[-1])[1]:
            best.append(item)
    return best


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
