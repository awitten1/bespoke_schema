import math

import pytest

from bespoke_schema.optimize.frontier import hypervolume


def test_hypervolume_of_one_point_is_a_rectangle():
    assert hypervolume([(1.0, 0.5)]) == pytest.approx(math.log(3) * math.log(2))


def test_hypervolume_adds_only_new_area():
    first, second = (1.0, 0.5), (1.5, 0.25)
    expected = math.log(3) * math.log(2) + math.log(2) * math.log(2)
    assert hypervolume([first, second]) == pytest.approx(expected)
    assert hypervolume([first, second, (2.0, 0.4)]) == pytest.approx(expected)


def test_useless_points_score_nothing():
    assert hypervolume([(1.0, 1.0), (3.5, 0.1), (1.0, math.inf)]) == 0
