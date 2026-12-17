"""What a proposer sees, and what it returns."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.results import Evaluation, Pool, VerifiedPoint
from bespoke_schema.optimize.frontier import best_points, hypervolume


@dataclass(frozen=True)
class Round:
    """One proposal and everything learned from it."""

    number: int
    proposal: Proposal
    problems: tuple[str, ...]  # why the proposal was invalid; if any, nothing was evaluated
    evaluation: Evaluation
    verified: tuple[VerifiedPoint, ...]  # complete designs built and measured this round
    seconds_spent: Mapping[str, float]  # budget used since the search began, by category


@dataclass(frozen=True)
class SearchState:
    """Everything known so far. Each round produces a new state."""

    pool: Pool
    original: VerifiedPoint
    remaining_seconds: float
    rounds: tuple[Round, ...] = ()

    @property
    def verified(self) -> tuple[VerifiedPoint, ...]:
        return (self.original, *(point for round in self.rounds for point in round.verified))

    @property
    def frontier(self) -> list[VerifiedPoint]:
        """The tradeoff curve, using only designs that were built and measured in full."""
        return best_points(self.verified)

    @property
    def hypervolume(self) -> float:
        return hypervolume(point.ratios for point in self.verified)


class Proposer(Protocol):
    def propose(self, state: SearchState) -> Proposal | None:
        """Suggest something new, or return None when there are no more ideas.

        `state.rounds[-1]` shows how the previous proposal did, including why it was invalid.
        """
        ...
