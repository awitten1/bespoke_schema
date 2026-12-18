"""The loop runs against a fake evaluator, so these tests need no database."""

import csv
import json
import math
from pathlib import Path

import pytest
from examples import WORKLOAD, measured, option, view

from bespoke_schema.budget import Budget
from bespoke_schema.config import SearchConfig
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.results import (
    Design,
    Evaluation,
    MeasuredOption,
    Pool,
    Rejection,
    VerifiedDesign,
)
from bespoke_schema.propose.scripted import ScriptedProposer
from bespoke_schema.report import format_frontier, format_round
from bespoke_schema.run_store import RunStore
from bespoke_schema.search import Search

READS_V = option("totals", "v", sql="SELECT x FROM {{v}}")
GOOD = Proposal((view("v"),), (READS_V,), "a fast view")
INVALID = Proposal((view("unused"),))


class FakeEvaluator:
    """Every evaluation and verification takes 10 seconds. `slowdown` imitates timing drift."""

    def __init__(self, verification_fails: bool = False):
        self.verified = []
        self.slowdown = 1.0
        self._verification_fails = verification_fails

    def evaluate_original(self) -> Pool:
        options = (measured("totals", 100, "sales"), measured("brands", 100, "sales", "products"))
        return Pool(dict(WORKLOAD.base_tables), {"sales": 10_240, "products": 10_240}, options)

    def evaluate(self, proposal, pool) -> Evaluation:
        latency = measured("totals", 10, "v").latency
        return Evaluation(
            sizes={s.name: 1024 for s in proposal.structures},
            options=tuple(MeasuredOption(o, latency) for o in proposal.options),
            seconds=10,
        )

    def verify(self, design, known, split) -> VerifiedDesign:
        assert split == "train"
        self.verified.append(design)
        is_original = design.structures == set(WORKLOAD.base_tables)
        failed = self._verification_fails and not is_original
        return VerifiedDesign(
            design=design,
            storage_bytes=design.storage_bytes or 30_720,
            latencies={},
            time_ms=math.inf if failed else (design.time_ms or 50) * self.slowdown,
            rejections=(Rejection("totals", "broke"),) if failed else (),
            seconds=10,
        )


def run(*proposals, evaluator=None, budget_minutes=30.0, max_rounds=20, after_round=None):
    settings = SearchConfig(budget_minutes, max_rounds, 3, Path("unused"))
    search = Search(
        WORKLOAD, evaluator or FakeEvaluator(), settings, ("source",), Budget(budget_minutes * 60)
    )
    return search.run(ScriptedProposer(proposals), after_round or (lambda state: None))


def test_a_good_idea_improves_the_curve():
    state, reason = run(GOOD)
    assert reason == "the proposer had no more ideas"
    assert [point.time_ratio for point in state.frontier] == pytest.approx([1.0, 0.55])
    assert state.hypervolume > 0


def test_an_invalid_proposal_is_reported_and_the_search_continues():
    state, _ = run(INVALID, GOOD)
    first, second = state.rounds
    assert "no option reads this table" in first.problems[0]
    assert first.seconds_spent == {} and "unused" not in state.pool.structures
    assert second.problems == () and second.verified


def test_later_rounds_can_use_earlier_structures():
    reuses_v = Proposal((), (option("brands", "v", sql="SELECT x FROM {{v}}"),))
    assert run(GOOD, reuses_v)[0].rounds[1].problems == ()
    assert run(reuses_v)[0].rounds[0].problems != ()


def test_evaluating_and_verifying_are_both_charged():
    state, _ = run(GOOD)
    # Verifying costs two builds: the new design, and the original for comparison.
    assert state.rounds[0].seconds_spent == {"evaluate": 10, "verify": 20}
    assert state.remaining_seconds == 30 * 60 - 30


def test_the_search_stops_when_the_budget_runs_out():
    state, reason = run(GOOD, INVALID, budget_minutes=0.1)
    assert reason == "the budget ran out" and len(state.rounds) == 1


def test_the_round_limit_stops_a_proposer_that_is_always_wrong():
    state, reason = run(*[INVALID] * 10, max_rounds=3)
    assert reason == "the round limit was reached" and len(state.rounds) == 3


def test_a_design_is_verified_only_once():
    evaluator = FakeEvaluator()
    run(GOOD, Proposal((), ()), Proposal((), ()), evaluator=evaluator)
    with_view = [design for design in evaluator.verified if "v" in design.structures]
    assert len(with_view) == 1


def test_timing_drift_does_not_look_like_a_slower_design():
    evaluator = FakeEvaluator()

    class SlowsDownAfterTheStart(ScriptedProposer):
        def propose(self, state):
            evaluator.slowdown = 2.0
            return super().propose(state)

    settings = SearchConfig(30, 20, 3, Path("unused"))
    search = Search(WORKLOAD, evaluator, settings, ("source",), Budget(30 * 60))
    state, _ = search.run(SlowsDownAfterTheStart([GOOD]), lambda state: None)
    assert state.rounds[0].verified[0].time_ratio == pytest.approx(0.55)


def test_a_design_that_fails_verification_never_reaches_the_curve():
    state, _ = run(GOOD, evaluator=FakeEvaluator(verification_fails=True))
    assert state.rounds[0].verified[0].result.rejections
    assert [point.ratios for point in state.frontier] == [(1.0, 1.0)]
    assert state.hypervolume == 0


def test_saved_files_show_what_happened_in_each_round(tmp_path):
    store = RunStore(tmp_path, "test", {"clickhouse_version": "1.2"})
    evaluator = FakeEvaluator(verification_fails=True)
    state, reason = run(INVALID, GOOD, evaluator=evaluator, after_round=store.save_round)
    store.save_end(state, reason)

    def read(name):
        return json.loads((store.directory / name).read_text())

    assert read("run.json")["stopped_because"] == reason
    assert "no option reads this table" in read("round_01.json")["problems"][0]
    second = read("round_02.json")
    assert second["proposal"]["rationale"] == "a fast view"
    assert second["verified"][0]["rejections"][0]["reason"] == "broke"
    assert second["verified"][0]["time_ratio"] is None
    progress = list(csv.DictReader((store.directory / "progress.csv").open()))
    assert [row["seconds_spent"] for row in progress] == ["0.0", "30.0"]
    assert len(list(csv.DictReader((store.directory / "frontier.csv").open()))) == 1


def test_submitted_designs_are_measured_exactly_as_they_are(tmp_path):
    options = {"totals": READS_V, "brands": option("brands", "sales", "products")}
    kept = frozenset({"sales", "products", "v"})
    small, same = (Design(kept, options, storage_limit=limit) for limit in (1.25, 2.0))
    evaluator = FakeEvaluator()
    store = RunStore(tmp_path, "test", {})
    proposal = Proposal((view("v"),), (READS_V,), designs=(small, same))
    state, _ = run(proposal, evaluator=evaluator, after_round=store.save_round)

    only_round = state.rounds[0]
    assert only_round.problems == () and only_round.evaluation == Evaluation()
    assert [p.result.design for p in only_round.verified] == [small]  # the repeat is not rebuilt
    assert only_round.seconds_spent == {"verify": 20}
    saved = json.loads((store.directory / "round_01.json").read_text())["verified"][0]
    assert saved["storage_limit"] == 1.25 and saved["predicted_time_ms"] is None
    report = format_round(state) + format_frontier(state.frontier, WORKLOAD.base_tables)
    assert "(limit 1.25x, exceeded)" in report
