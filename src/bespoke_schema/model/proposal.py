"""Proposals: a batch of ideas from a proposer, waiting to be evaluated."""

import tomllib
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.results import Design
from bespoke_schema.model.structure import Projection, SkipIndex, Structure, Table


@dataclass(frozen=True)
class Proposal:
    """If `designs` is empty, the solver combines the structures and options into designs."""

    structures: tuple[Structure, ...]
    options: tuple[QueryOption, ...] = ()
    rationale: str = ""
    designs: tuple[Design, ...] = ()


def read_proposal(path: Path) -> Proposal:
    """Read a handwritten proposal from a TOML file."""
    return proposal_from_dict(tomllib.loads(path.read_text()))


def proposal_from_dict(content: Mapping[str, Any]) -> Proposal:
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


def proposal_to_dict(proposal: Proposal) -> dict[str, Any]:
    """The reverse of `proposal_from_dict`, with the same layout as a proposal file.

    Files cannot contain designs, so those are left out.
    """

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
