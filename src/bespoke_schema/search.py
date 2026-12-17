"""The search loop: propose, evaluate, solve, verify, repeat.

The budget is checked between rounds, so the last round may run past the limit. Each round records
the time spent so far, which lets results be compared at exactly the same budget.
"""

from collections.abc import Callable

from bespoke_schema.budget import Budget
from bespoke_schema.config import SearchConfig
from bespoke_schema.evaluate.evaluator import Evaluator
from bespoke_schema.evaluate.validator import find_problems
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.results import Evaluation, Pool, VerifiedPoint
from bespoke_schema.model.workload import Workload
from bespoke_schema.optimize.frontier import most_promising, solve_frontier
from bespoke_schema.optimize.selector import original_design
from bespoke_schema.propose.base import Proposer, Round, SearchState


class Search:
    def __init__(
        self,
        workload: Workload,
        evaluator: Evaluator,
        settings: SearchConfig,
        private_databases: tuple[str, ...],
    ):
        self._workload = workload
        self._evaluator = evaluator
        self._settings = settings
        self._private_databases = private_databases
        self._budget = Budget(settings.budget_minutes * 60)

    def run(
        self, proposer: Proposer, after_round: Callable[[SearchState], None]
    ) -> tuple[SearchState, str]:
        """Search until something stops it. Returns the final state and the reason it stopped."""
        state = self._start()
        while True:
            if self._budget.exhausted:
                return state, "the budget ran out"
            if len(state.rounds) >= self._settings.max_rounds:
                return state, "the round limit was reached"
            proposal = proposer.propose(state)
            if proposal is None:
                return state, "the proposer had no more ideas"
            state = self._run_round(proposal, state)
            after_round(state)

    def _start(self) -> SearchState:
        """Measure the original design. This is the same for every proposer, so it is free."""
        pool = self._evaluator.evaluate_original()
        self._original_design = original_design(pool, self._workload)
        result = self._evaluator.verify(self._original_design, pool.structures, "train")
        return SearchState(
            pool=pool,
            original=VerifiedPoint.compare(result, result),
            remaining_seconds=self._budget.remaining_seconds,
        )

    def _run_round(self, proposal: Proposal, state: SearchState) -> SearchState:
        pool, evaluation, verified = state.pool, Evaluation(), ()
        problems = find_problems(
            proposal, self._workload, state.pool.structures, self._private_databases
        )
        if not problems:
            evaluation = self._evaluator.evaluate(proposal, state.pool)
            self._budget.charge("evaluate", evaluation.seconds)
            pool = state.pool.with_evaluation(proposal.structures, evaluation)
            verified = self._verify_new_designs(pool, state)

        this_round = Round(
            number=len(state.rounds) + 1,
            proposal=proposal,
            problems=tuple(problems),
            evaluation=evaluation,
            verified=verified,
            seconds_spent=self._budget.spent,
        )
        return SearchState(
            pool=pool,
            original=state.original,
            remaining_seconds=self._budget.remaining_seconds,
            rounds=(*state.rounds, this_round),
        )

    def _verify_new_designs(self, pool: Pool, state: SearchState) -> tuple[VerifiedPoint, ...]:
        """Build and measure the designs most likely to improve the curve."""
        already_verified = {point.result.design.key for point in state.verified}
        predicted = solve_frontier(pool, self._workload)
        designs = most_promising(
            [design for design in predicted if design.key not in already_verified],
            original=self._original_design,
            known_points=[point.ratios for point in state.verified],
            limit=self._settings.verify_per_round,
        )
        if not designs:
            return ()

        # Timings drift over hours, so compare with the original as it performs right now.
        original, *results = [
            self._evaluator.verify(design, pool.structures, "train")
            for design in (self._original_design, *designs)
        ]
        self._budget.charge("verify", original.seconds + sum(r.seconds for r in results))
        return tuple(VerifiedPoint.compare(result, original) for result in results)
