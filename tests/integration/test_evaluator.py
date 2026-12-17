from dataclasses import replace
from pathlib import Path

import pytest

from bespoke_schema.model.proposal import Proposal, read_proposal
from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.structure import Projection
from bespoke_schema.optimize.frontier import solve_frontier
from bespoke_schema.propose.scripted import ScriptedProposer
from bespoke_schema.search import Search

pytestmark = pytest.mark.integration
EXAMPLE = read_proposal(Path("workloads/tpch/example_proposal.toml"))
VIEW = next(s for s in EXAMPLE.structures if s.name == "yearly_discounts")
VIEW_OPTION = next(o for o in EXAMPLE.options if o.template == "discount_cost")
LAYOUT = next(s for s in EXAMPLE.structures if s.name == "lineitem_by_ship_date")


@pytest.fixture(scope="module")
def original(setup):
    return setup[1].evaluate_original()


def test_the_example_proposal_works_from_start_to_finish(setup, original):
    workload, evaluator = setup
    evaluation = evaluator.evaluate(EXAMPLE, original)
    assert evaluation.rejections == ()
    assert set(evaluation.sizes) == {s.name for s in EXAMPLE.structures}
    assert all(size > 0 for size in evaluation.sizes.values())

    pool = original.with_evaluation(EXAMPLE.structures, evaluation)
    designs = solve_frontier(pool, workload)
    assert designs
    for design in designs:
        verified = evaluator.verify(design, pool.structures, "test")
        assert verified.rejections == ()
        assert verified.storage_bytes == pytest.approx(design.storage_bytes, rel=0.02)


def test_a_subtly_wrong_query_is_rejected(setup, original):
    wrong = replace(VIEW_OPTION, sql=VIEW_OPTION.sql.replace("l_quantity <", "l_quantity <="))
    evaluation = setup[1].evaluate(Proposal((VIEW,), (wrong,)), original)
    assert evaluation.options == ()
    assert "Wrong result for year=" in evaluation.rejections[0].reason


def test_a_layout_that_loses_rows_is_rejected(setup, original):
    lossy = replace(LAYOUT, populate_sql="SELECT * FROM {{lineitem}} WHERE l_linenumber < 7")
    evaluation = setup[1].evaluate(Proposal((lossy,)), original)
    assert evaluation.sizes == {} and evaluation.options == ()
    assert "Keep every row and column" in evaluation.rejections[0].reason


def test_a_layout_that_loses_precision_is_rejected(setup, original):
    narrow = LAYOUT.create_body.replace("l_partkey       Int32", "l_partkey       Int8")
    assert narrow != LAYOUT.create_body
    evaluation = setup[1].evaluate(Proposal((replace(LAYOUT, create_body=narrow),)), original)
    assert "Keep every row and column" in evaluation.rejections[0].reason


def test_scratch_is_empty_after_a_failed_build(setup, original, scratch_tables):
    broken = Projection("broken", "lineitem", "SELECT no_such_column ORDER BY no_such_column")
    evaluation = setup[1].evaluate(Proposal((VIEW, broken), (VIEW_OPTION,)), original)
    assert any("no_such_column" in rejection.reason for rejection in evaluation.rejections)
    assert "yearly_discounts" in evaluation.sizes  # one bad idea does not sink the others
    assert scratch_tables() == []


def test_a_query_may_name_a_new_layout_directly(setup, original):
    template = setup[0].templates["discount_cost"]
    sql = template.sql.replace("{{lineitem}}", "{{lineitem_by_ship_date}}")
    by_name = QueryOption("discount_cost", sql, frozenset({LAYOUT.name}))
    evaluation = setup[1].evaluate(Proposal((LAYOUT,), (by_name,)), original)
    assert evaluation.rejections == ()
    assert by_name in [measured.option for measured in evaluation.options]


def test_a_search_builds_on_earlier_rounds(setup, config):
    paths = sorted(Path("workloads/tpch/example_search").glob("*.toml"))
    search = Search(*setup, config.search, private_databases=("test_source", "test_scratch"))
    proposer = ScriptedProposer([read_proposal(path) for path in paths])
    state, reason = search.run(proposer, lambda state: None)
    assert reason == "the proposer had no more ideas"
    assert [(r.problems, r.evaluation.rejections) for r in state.rounds] == [((), ())] * 3
    assert state.hypervolume > 0
    assert state.rounds[-1].seconds_spent["verify"] > 0
