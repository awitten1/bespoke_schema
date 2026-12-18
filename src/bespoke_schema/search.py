"""The search loop: propose, evaluate, solve, verify, repeat.

If a proposer submits complete designs, they go straight to verification.

The budget is checked between rounds, so the last round may run past the limit. Each round records
the time spent so far, which lets results be compared at exactly the same budget.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence

from bespoke_schema.budget import Budget
from bespoke_schema.config import SearchConfig
from bespoke_schema.evaluate.evaluator import Evaluator
from bespoke_schema.evaluate.validator import find_problems
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.results import Design, Evaluation, Pool, VerifiedPoint
from bespoke_schema.model.structure import Structure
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
        budget: Budget,
    ):
        """`budget` can be shared with a proposer that also uses database time."""
        self._workload = workload
        self._evaluator = evaluator
        self._settings = settings
        self._private_databases = private_databases
        self._budget = budget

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
            if proposal.designs:
                designs = self._not_yet_verified(proposal.designs, state)
            else:
                evaluation = self._evaluator.evaluate(proposal, state.pool)
                self._budget.charge("evaluate", evaluation.seconds)
                pool = state.pool.with_evaluation(proposal.structures, evaluation)
                designs = self._choose_designs(pool, state)
            known = {**pool.structures, **{s.name: s for s in proposal.structures}}
            verified = self._verify(designs, known)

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

    def _choose_designs(self, pool: Pool, state: SearchState) -> list[Design]:
        """Let the solver combine structures, then pick the designs likeliest to help."""
        return most_promising(
            self._not_yet_verified(solve_frontier(pool, self._workload), state),
            original=self._original_design,
            known_points=[point.ratios for point in state.verified],
            limit=self._settings.verify_per_round,
        )

    def _not_yet_verified(self, designs: Iterable[Design], state: SearchState) -> list[Design]:
        """Leave out designs measured earlier, and repeats within `designs`."""
        seen = {point.result.design.key for point in state.verified}
        new = []
        for design in designs:
            if design.key not in seen:
                seen.add(design.key)
                new.append(design)
        return new

    def _verify(
        self, designs: Sequence[Design], known: Mapping[str, Structure]
    ) -> tuple[VerifiedPoint, ...]:
        """Build and measure complete designs."""
        if not designs:
            return ()

        # Timings drift over hours, so compare with the original as it performs right now.
        original, *results = [
            self._evaluator.verify(design, known, "train")
            for design in (self._original_design, *designs)
        ]
        self._budget.charge("verify", original.seconds + sum(r.seconds for r in results))
        return tuple(VerifiedPoint.compare(result, original) for result in results)
