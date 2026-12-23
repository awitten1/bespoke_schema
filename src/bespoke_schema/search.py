"""The search loop: propose, verify, repeat.

A proposer submits complete designs, and each one is built and measured in full.

The budget is checked between rounds, so the last round may run past the limit. Each round records
the time spent so far, which lets results be compared at exactly the same budget.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence

from bespoke_schema.budget import Budget
from bespoke_schema.config import SearchConfig
from bespoke_schema.evaluate.evaluator import Evaluator
from bespoke_schema.evaluate.validator import find_problems
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.results import Design, Pool, VerifiedDesign, VerifiedPoint
from bespoke_schema.model.structure import Structure
from bespoke_schema.model.workload import Workload
from bespoke_schema.propose.base import Proposer, Round, SearchState


def original_design(original: Pool) -> Design:
    """The untouched tables and queries, which every other design is compared with."""
    return Design(
        structures=frozenset(original.structures),
        options={measured.option.template: measured.option for measured in original.options},
    )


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
        """Start from the original design, whose measurement is cached and free for everyone."""
        pool = self._evaluator.evaluate_original()
        self._original_design = original_design(pool)
        templates = self._workload.templates
        result = VerifiedDesign(
            design=self._original_design,
            storage_bytes=sum(pool.sizes.values()),
            latencies={m.option.template: m.latency for m in pool.options},
            time_ms=sum(
                templates[m.option.template].weight * m.latency.milliseconds for m in pool.options
            ),
        )
        return SearchState(
            pool=pool,
            original=VerifiedPoint.compare(result, result),
            remaining_seconds=self._budget.remaining_seconds,
        )

    def _run_round(self, proposal: Proposal, state: SearchState) -> SearchState:
        verified: tuple[VerifiedPoint, ...] = ()
        problems = find_problems(
            proposal, self._workload, state.pool.structures, self._private_databases
        )
        if not problems:
            known = {**state.pool.structures, **{s.name: s for s in proposal.structures}}
            verified = self._verify(self._not_yet_verified(proposal.designs, state), known)

        this_round = Round(
            number=len(state.rounds) + 1,
            proposal=proposal,
            problems=tuple(problems),
            verified=verified,
            seconds_spent=self._budget.spent,
        )
        return SearchState(
            pool=state.pool,
            original=state.original,
            remaining_seconds=self._budget.remaining_seconds,
            rounds=(*state.rounds, this_round),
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
