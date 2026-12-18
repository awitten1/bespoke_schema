from dataclasses import replace

import pytest
from examples import BODY, WORKLOAD, option, view

from bespoke_schema.evaluate.validator import find_problems
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.results import Design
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
        ([view("sales")], [], "already used"),
        ([Table("l", "(x UInt8) ENGINE = SummingMergeTree ORDER BY x", "")], [], "ENGINE"),
        ([Table("l", BODY, "SELECT * FROM {{v}}")], [], "only read base tables"),
        ([Table("l", BODY, "SELECT {x:UInt8}")], [], "cannot use query parameters"),
        ([Projection("p", "nowhere", "SELECT x")], [], "not a known table"),
        ([view("v")], [], "no option reads this table"),
        ([], [option("missing")], "no such template"),
        ([], [option("totals", "ghost")], "unknown structures ghost"),
        ([], [option("totals", sql="SELECT 1 FROM {{v}}")], "does not list them in requires"),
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


def test_queries_cannot_change_settings():
    cached = option("totals", "sales", sql="SELECT 1 FROM {{sales}} SETTINGS use_query_cache = 1")
    assert any("remove SETTINGS" in problem for problem in problems(options=[cached]))


@pytest.mark.parametrize(
    ("kept", "expected"),
    [
        ({"v", "p"}, None),
        ({"ghost"}, "lists unknown structures ghost"),
        ({"p"}, "its queries read v. Add them"),
        ({"v", "w"}, "pays for w, but none of its queries read it"),
        ({"v", "q"}, "includes q, but not its host w"),
    ],
)
def test_designs_must_fit_together(kept, expected):
    structures = (view("v"), view("w"), Projection("p", "v", "SELECT x"))
    structures += (Projection("q", "w", "SELECT x"),)
    reads_w = option("totals", "w", sql="SELECT x FROM {{w}}")
    design = Design(frozenset(kept | set(WORKLOAD.base_tables)), {"totals": VIEW_OPTION})
    design = replace(design, storage_limit=1.5)
    proposal = Proposal(structures, (VIEW_OPTION, reads_w), designs=(design,))
    found = find_problems(proposal, WORKLOAD, {}, ())
    assert found == [] if expected is None else any(expected in problem for problem in found)
