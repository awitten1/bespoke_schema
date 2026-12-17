import math

import pytest

from bespoke_schema.model.results import Design
from bespoke_schema.optimize.frontier import (
    hypervolume,
    keep_best_tradeoffs,
    most_promising,
)


def design(storage: int, time: float) -> Design:
    return Design(frozenset(), {}, storage, time)


def test_dominated_and_tied_designs_are_dropped():
    designs = [design(3, 5), design(1, 10), design(2, 5), design(2, 12), design(4, 1)]
    assert [(d.storage_bytes, d.time_ms) for d in keep_best_tradeoffs(designs)] == [
        (1, 10),
        (2, 5),
        (4, 1),
    ]


def test_hypervolume_of_one_point_is_a_rectangle():
    assert hypervolume([(1.0, 0.5)]) == pytest.approx(math.log(3) * math.log(2))


def test_hypervolume_adds_only_new_area():
    first, second = (1.0, 0.5), (1.5, 0.25)
    expected = math.log(3) * math.log(2) + math.log(2) * math.log(2)
    assert hypervolume([first, second]) == pytest.approx(expected)
    assert hypervolume([first, second, (2.0, 0.4)]) == pytest.approx(expected)


def test_useless_points_score_nothing():
    assert hypervolume([(1.0, 1.0), (3.5, 0.1), (1.0, math.inf)]) == 0


def test_most_promising_prefers_big_gains_and_skips_redundant_designs():
    original = design(100, 100)
    big, similar, small_but_cheap = design(110, 20), design(112, 19.9), design(60, 80)
    slower = design(50, 120)
    known = [(1.0, 1.0)]
    candidates = [similar, slower, small_but_cheap, big]
    chosen = most_promising(candidates, original, known, limit=4)
    assert len(chosen) == 2
    assert small_but_cheap in chosen and slower not in chosen
    assert len(most_promising(candidates, original, known, limit=1)) == 1
    assert most_promising([big], original, [(1.0, 0.1)], limit=3) == []
