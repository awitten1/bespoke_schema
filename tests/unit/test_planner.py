from examples import WORKLOAD, option, view

from bespoke_schema.evaluate.planner import group_by_build, options_to_measure
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.structure import SkipIndex


def plan(*structures, options=(), earlier_options=()):
    known = {**WORKLOAD.base_tables, "v": view("v"), **{s.name: s for s in structures}}
    proposal = Proposal(tuple(structures), tuple(options))
    return options_to_measure(proposal, WORKLOAD, known, earlier_options), known


def test_an_index_on_a_base_table_is_tried_on_every_query_that_reads_it():
    for_sales, _ = plan(SkipIndex("i", "sales", "x TYPE minmax"))
    for_products, _ = plan(SkipIndex("i", "products", "x TYPE minmax"))
    assert [o.template for o in for_sales] == ["totals", "brands"]
    assert [o.template for o in for_products] == ["brands"]


def test_a_new_table_is_tried_only_on_queries_written_for_it():
    reads_w = option("totals", "w", sql="SELECT x FROM {{w}}")
    options, _ = plan(view("w"), options=[reads_w])
    assert options == [reads_w]


def test_an_index_on_a_view_is_tried_on_queries_from_earlier_rounds():
    reads_view = option("totals", "v", sql="SELECT x FROM {{v}}")
    options, _ = plan(SkipIndex("i", "v", "x TYPE minmax"), earlier_options=[reads_view])
    assert [o.requires for o in options] == [{"v", "i"}]


def test_options_with_the_same_structures_share_a_build():
    index = SkipIndex("i", "sales", "x TYPE minmax")
    options, known = plan(index)
    groups = group_by_build(options, known)
    assert list(groups) == [{"i", "sales"}]
    assert len(groups[frozenset({"i", "sales"})]) == 2
