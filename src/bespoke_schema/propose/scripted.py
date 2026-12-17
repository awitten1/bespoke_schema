"""Plays back prepared proposals, one per round. Useful for tests and for trying ideas by hand."""

from collections.abc import Iterable

from bespoke_schema.model.proposal import Proposal
from bespoke_schema.propose.base import SearchState


class ScriptedProposer:
    def __init__(self, proposals: Iterable[Proposal]):
        self._proposals = iter(proposals)

    def propose(self, state: SearchState) -> Proposal | None:
        return next(self._proposals, None)
