"""Practice runs evaluate a proposal piece by piece. These tests run that on the real database."""

from dataclasses import replace

import pytest
from handwritten import read_proposal

from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.structure import Projection

pytestmark = pytest.mark.integration
EXAMPLE = read_proposal()
VIEW = next(s for s in EXAMPLE.structures if s.name == "yearly_discounts")
VIEW_OPTION = next(o for o in EXAMPLE.options if o.template == "discount_cost")
COPY = next(s for s in EXAMPLE.structures if s.name == "lineitem_by_ship_date")
COPY_OPTIONS = tuple(o for o in EXAMPLE.options if COPY.name in o.requires)


@pytest.fixture(scope="module")
def original(setup):
    return setup[1].evaluate_original()


def test_the_example_proposal_is_built_checked_and_measured(setup, original):
    evaluation = setup[1].evaluate(EXAMPLE, original)
    assert evaluation.rejections == ()
    assert set(evaluation.sizes) == {s.name for s in EXAMPLE.structures}
    assert all(size > 0 for size in evaluation.sizes.values())
    assert {measured.option for measured in evaluation.options} >= set(EXAMPLE.options)


def test_a_subtly_wrong_query_is_rejected(setup, original):
    wrong = replace(VIEW_OPTION, sql=VIEW_OPTION.sql.replace("l_quantity <", "l_quantity <="))
    evaluation = setup[1].evaluate(Proposal((VIEW,), (wrong,)), original)
    assert evaluation.options == ()
    assert "Wrong result for year=" in evaluation.rejections[0].reason


def test_a_table_that_loses_rows_is_rejected(setup, original):
    lossy = replace(COPY, populate_sql=COPY.populate_sql + "WHERE l_quantity < 40")
    evaluation = setup[1].evaluate(Proposal((lossy,), COPY_OPTIONS), original)
    assert evaluation.options == () and len(evaluation.rejections) == 2
    assert all("Wrong result" in rejection.reason for rejection in evaluation.rejections)


def test_scratch_is_empty_after_a_failed_build(setup, original, scratch_tables):
    broken = Projection("broken", "lineitem", "SELECT no_such_column ORDER BY no_such_column")
    evaluation = setup[1].evaluate(Proposal((VIEW, broken), (VIEW_OPTION,)), original)
    assert any("no_such_column" in rejection.reason for rejection in evaluation.rejections)
    assert "yearly_discounts" in evaluation.sizes  # one bad idea does not sink the others
    assert scratch_tables() == []
