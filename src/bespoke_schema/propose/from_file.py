"""Proposes the one design in a file, so that anything able to write a file can be a designer."""

from bespoke_schema.model.proposal import Proposal
from bespoke_schema.propose.base import SearchState


class FileProposer:
    def __init__(self, proposal: Proposal):
        self._proposal: Proposal | None = proposal

    def propose(self, state: SearchState) -> Proposal | None:
        proposal, self._proposal = self._proposal, None
        return proposal
