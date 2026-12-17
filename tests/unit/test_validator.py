import pytest
from examples import BODY, WORKLOAD, layout, option, view

from bespoke_schema.evaluate.validator import find_problems
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.structure import Projection, Table

VIEW_OPTION = option("totals", "v", sql="SELECT x FROM {{v}} WHERE x = {x:UInt8}")


def problems(*structures, options=(), earlier=None):
    proposal = Proposal(tuple(structures), tuple(options))
    return find_problems(proposal, WORKLOAD, earlier or {}, private_databases=("source",))


def test_a_good_proposal_has_no_problems():
    index_on_view = Projection("p", host="v", definition="SELECT x ORDER BY x")
    assert problems(view("v"), index_on_view, options=[VIEW_OPTION]) == []


def test_structures_may_build_on_earlier_rounds():
    projection = Projection("p", host="v", definition="SELECT x ORDER BY x")
    assert problems(projection, earlier={"v": view("v")}) == []


@pytest.mark.parametrize(
    ("structures", "options", "expected"),
    [
        ([view("Bad-Name")], [], "not a valid name"),
        ([layout("sales", "sales")], [], "already used"),
        ([layout("l", "nothing")], [], "not a base table"),
        ([Table("l", "(x UInt8) ENGINE = SummingMergeTree ORDER BY x", "", "sales")], [], "ENGINE"),
        ([Table("l", BODY, "SELECT * FROM {{v}}", "sales")], [], "only read base tables"),
        ([Table("l", BODY, "SELECT {x:UInt8}", "sales")], [], "cannot use query parameters"),
        ([Projection("p", "nowhere", "SELECT x")], [], "not a known table"),
        ([view("v")], [], "no option reads this view"),
        ([], [option("missing")], "no such template"),
        ([], [option("totals", "ghost")], "unknown structures ghost"),
        ([], [option("totals", sql="SELECT 1 FROM {{v}}")], "does not list them in requires"),
        (
            [layout("l", "sales")],
            [option("totals", "l", "sales")],
            "keeps only one layout per base table",
        ),
        (
            [Projection("p", "sales", "SELECT x")],
            [option("totals", "p", sql="SELECT 1 FROM {{p}}")],
            "Read the host table",
        ),
        ([], [option("totals", sql="SELECT {y:UInt8}")], "unknown parameters y"),
        ([], [option("totals", sql="SELECT 1 FROM source.sales")], "instead of 'source.table'"),
    ],
)
def test_each_mistake_gets_a_helpful_message(structures, options, expected):
    assert any(expected in problem for problem in problems(*structures, options=options))
