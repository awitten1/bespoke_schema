"""Formats results as plain text for the terminal."""

from collections.abc import Iterable

from bespoke_schema.model.results import VerifiedPoint
from bespoke_schema.propose.base import SearchState

MEBIBYTE = 1024 * 1024


def format_round(state: SearchState) -> str:
    """Summarize the latest round of a search."""
    latest = state.rounds[-1]
    lines = [f"\nRound {latest.number}: {latest.proposal.rationale}"]
    lines += [f"  invalid: {problem}" for problem in latest.problems]
    for point in latest.verified:
        lines.append(
            f"  verified a design with {point.storage_ratio:.2f}x storage, "
            f"{point.time_ratio:.2f}x time{_describe_limit(point)}"
        )
        lines += [f"    failed: {r.subject}: {r.reason}" for r in point.result.rejections]
    lines.append(
        f"  score {state.hypervolume:.3f}, {sum(latest.seconds_spent.values()):.0f} s spent, "
        f"{state.remaining_seconds:.0f} s left"
    )
    return "\n".join(lines)


def _describe_limit(point: VerifiedPoint) -> str:
    limit = point.result.design.storage_limit
    if limit is None:
        return ""
    return f" (limit {limit:g}x{', exceeded' if point.storage_ratio > limit else ''})"


def format_frontier(points: Iterable[VerifiedPoint], base_tables: Iterable[str]) -> str:
    lines = [
        "Tradeoff curve (each design was built and measured in full)",
        f"  {'storage':>11}{'ratio':>8}{'time':>11}{'ratio':>8}   structures",
    ]
    for point in points:
        result = point.result
        added = sorted(result.design.structures - set(base_tables)) or ["(original)"]
        lines.append(
            f"  {result.storage_bytes / MEBIBYTE:>7.1f} MiB{point.storage_ratio:>7.2f}x"
            f"{result.time_ms:>8.2f} ms{point.time_ratio:>7.2f}x"
            f"   {', '.join(added)}"
        )
        lines += [f"    failed: {r.subject}: {r.reason}" for r in result.rejections]
    return "\n".join(lines)
