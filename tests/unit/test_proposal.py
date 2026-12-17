from pathlib import Path

from bespoke_schema.model.proposal import proposal_from_dict, proposal_to_dict, read_proposal


def test_a_proposal_survives_being_saved_and_read_back():
    proposal = read_proposal(Path("workloads/tpch/example_proposal.toml"))
    assert proposal_from_dict(proposal_to_dict(proposal)) == proposal
