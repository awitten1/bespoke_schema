"""Proposals: a batch of ideas from a proposer, waiting to be evaluated."""

from dataclasses import asdict, dataclass
from typing import Any

from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.results import Design
from bespoke_schema.model.structure import Projection, SkipIndex, Structure, Table


@dataclass(frozen=True)
class Proposal:
    """Structures, the rewritten queries that use them, and the complete designs to measure."""

    structures: tuple[Structure, ...]
    options: tuple[QueryOption, ...] = ()
    rationale: str = ""
    designs: tuple[Design, ...] = ()


def proposal_to_dict(proposal: Proposal) -> dict[str, Any]:
    """A plain layout for saving. Designs are saved with their measurements instead."""

    def entries(kind: type) -> list[dict[str, Any]]:
        return [asdict(s) for s in proposal.structures if isinstance(s, kind)]

    return {
        "rationale": proposal.rationale,
        "tables": entries(Table),
        "projections": entries(Projection),
        "skip_indexes": entries(SkipIndex),
        "options": [
            {"template": o.template, "requires": sorted(o.requires), "sql": o.sql}
            for o in proposal.options
        ],
    }
