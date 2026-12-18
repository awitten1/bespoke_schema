"""Formats results as plain text for the terminal."""

from collections.abc import Iterable

from bespoke_schema.model.results import MeasuredOption, Rejection, VerifiedPoint
from bespoke_schema.propose.base import SearchState

MEBIBYTE = 1024 * 1024


def format_options(options: Iterable[MeasuredOption]) -> str:
    lines = ["Measured options"]
    for measured in options:
        structures = ", ".join(sorted(measured.option.requires))
        milliseconds = measured.latency.milliseconds
        lines.append(f"  {measured.option.template:<22}{milliseconds:>9.2f} ms   {structures}")
    return "\n".join(lines)


def format_rejections(rejections: Iterable[Rejection]) -> str:
    return "\n".join(f"  rejected: {r.subject}: {r.reason}" for r in rejections)


def format_round(state: SearchState) -> str:
    """Summarize the latest round of a search."""
    latest = state.rounds[-1]
    lines = [f"\nRound {latest.number}: {latest.proposal.rationale}"]
    lines += [f"  invalid: {problem}" for problem in latest.problems]
    if latest.evaluation.rejections:
        lines.append(format_rejections(latest.evaluation.rejections))
    for name, size in latest.evaluation.sizes.items():
        lines.append(f"  built {name} ({size / MEBIBYTE:.1f} MiB)")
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


def _predicted(point: VerifiedPoint) -> str:
    predicted = point.result.design.time_ms
    return "-" if predicted is None else f"{predicted:.2f} ms"


def format_frontier(points: Iterable[VerifiedPoint], base_tables: Iterable[str]) -> str:
    lines = [
        "Tradeoff curve (each design was built and measured in full)",
        f"  {'storage':>11}{'ratio':>8}{'predicted':>13}{'actual':>11}{'ratio':>8}   structures",
    ]
    for point in points:
        result = point.result
        added = sorted(result.design.structures - set(base_tables)) or ["(original)"]
        lines.append(
            f"  {result.storage_bytes / MEBIBYTE:>7.1f} MiB{point.storage_ratio:>7.2f}x"
            f"{_predicted(point):>13}{result.time_ms:>8.2f} ms{point.time_ratio:>7.2f}x"
            f"   {', '.join(added)}"
        )
        lines += [f"    failed: {r.subject}: {r.reason}" for r in result.rejections]
    return "\n".join(lines)
