from decimal import Decimal

from bespoke_schema.evaluate.checker import same_rows


def test_number_types_may_differ_but_values_may_not():
    assert same_rows([("a", Decimal("5.00"))], [("a", 5)])
    assert not same_rows([("a", Decimal("5.00"))], [("a", Decimal("5.01"))])


def test_floats_allow_rounding_and_nan():
    assert same_rows([(0.1 + 0.2, float("nan"))], [(0.3, float("nan"))])
    assert not same_rows([(0.3,)], [(0.31,)])


def test_row_order_and_shape_matter():
    assert not same_rows([(1,), (2,)], [(2,), (1,)])
    assert not same_rows([(1,)], [(1,), (1,)])
    assert not same_rows([(1,)], [(1, 2)])
