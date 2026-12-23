"""Handwritten proposals for tests: read one from a file, or play several back in order."""

import tomllib
from collections.abc import Iterable
from pathlib import Path

from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.structure import Projection, SkipIndex, Table
from bespoke_schema.propose.base import SearchState

EXAMPLE_FILE = Path(__file__).parent.parent / "example_proposal.toml"


def read_proposal(path: Path = EXAMPLE_FILE) -> Proposal:
    content = tomllib.loads(path.read_text())
    return Proposal(
        structures=(
            *(Table(**entry) for entry in content.get("tables", [])),
            *(Projection(**entry) for entry in content.get("projections", [])),
            *(SkipIndex(**entry) for entry in content.get("skip_indexes", [])),
        ),
        options=tuple(
            QueryOption(entry["template"], entry["sql"], frozenset(entry["requires"]))
            for entry in content.get("options", [])
        ),
        rationale=content.get("rationale", ""),
    )


class ScriptedProposer:
    """Returns one prepared proposal per round."""

    def __init__(self, proposals: Iterable[Proposal]):
        self._proposals = iter(proposals)

    def propose(self, state: SearchState) -> Proposal | None:
        return next(self._proposals, None)
