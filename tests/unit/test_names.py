import pytest

from bespoke_schema.engine.names import fill_names, query_parameters, referenced_tables

SQL = """
SELECT 1 FROM {{sales}} JOIN {{ baskets }}
WHERE d = {discount:Decimal(4, 2)} AND x < {n:UInt8}
"""


def test_tables_and_parameters_are_told_apart():
    assert referenced_tables(SQL) == {"sales", "baskets"}
    assert query_parameters(SQL) == {"discount", "n"}


def test_fill_names_leaves_parameters_for_clickhouse():
    filled = fill_names(SQL, {"sales": "source.sales", "baskets": "source.baskets"})
    assert "FROM source.sales JOIN source.baskets" in filled
    assert "{discount:Decimal(4, 2)}" in filled


def test_unknown_table_is_an_error():
    with pytest.raises(KeyError):
        fill_names("SELECT 1 FROM {{missing}}", {})
