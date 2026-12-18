"""Saves a search as plain files, updated after every round.

run.json        the settings, the server version and, at the end, why the search stopped
round_01.json   one proposal, what was rejected, and what was measured
progress.csv    score against budget spent, one line per round
frontier.csv    the current tradeoff curve

Language model runs also save transcript.jsonl, which the LLM proposer writes itself.
"""

import csv
import json
from collections.abc import Iterable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from bespoke_schema.model.proposal import proposal_to_dict
from bespoke_schema.model.results import Rejection, VerifiedPoint
from bespoke_schema.propose.base import Round, SearchState


class RunStore:
    def __init__(self, runs_directory: Path, name: str, details: dict[str, Any]):
        started = datetime.now()
        self.directory = runs_directory / f"{started:%Y-%m-%d_%H%M%S}_{name}"
        self.directory.mkdir(parents=True)
        self._details = {"name": name, "started": started.isoformat(timespec="seconds"), **details}
        self._write_json("run.json", self._details)

    def save_round(self, state: SearchState) -> None:
        latest = state.rounds[-1]
        self._write_json(f"round_{latest.number:02}.json", _describe_round(latest))
        self._append_progress(latest, state.hypervolume)
        self._write_frontier(state.frontier)

    def save_end(self, state: SearchState, stopped_because: str, **details: Any) -> None:
        self._write_frontier(state.frontier)
        end = {"stopped_because": stopped_because, "hypervolume": state.hypervolume, **details}
        self._write_json("run.json", self._details | end)

    def _append_progress(self, latest: Round, score: float) -> None:
        path = self.directory / "progress.csv"
        is_new = not path.exists()
        with path.open("a", newline="") as file:
            writer = csv.writer(file)
            if is_new:
                writer.writerow(["round", "seconds_spent", "hypervolume"])
            seconds = sum(latest.seconds_spent.values())
            writer.writerow([latest.number, f"{seconds:.1f}", f"{score:.4f}"])

    def _write_frontier(self, points: Iterable[VerifiedPoint]) -> None:
        with (self.directory / "frontier.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(
                ["storage_ratio", "time_ratio", "storage_bytes", "time_ms", "predicted_time_ms"]
                + ["structures"]
            )
            for point in points:
                result = point.result
                predicted = result.design.time_ms
                writer.writerow(
                    [f"{point.storage_ratio:.4f}", f"{point.time_ratio:.4f}"]
                    + [result.storage_bytes, f"{result.time_ms:.3f}"]
                    + ["" if predicted is None else f"{predicted:.3f}"]
                    + [" ".join(sorted(result.design.structures))]
                )

    def _write_json(self, name: str, content: dict[str, Any]) -> None:
        text = json.dumps(content, indent=2, default=str)
        (self.directory / name).write_text(text + "\n")


def _describe_round(latest: Round) -> dict[str, Any]:
    return {
        "round": latest.number,
        "seconds_spent": latest.seconds_spent,
        "proposal": proposal_to_dict(latest.proposal),
        "problems": latest.problems,
        "rejections": _describe_rejections(latest.evaluation.rejections),
        "sizes": latest.evaluation.sizes,
        "measured": [
            {
                "template": measured.option.template,
                "requires": sorted(measured.option.requires),
                **asdict(measured.latency),
            }
            for measured in latest.evaluation.options
        ],
        "verified": [_describe_point(point) for point in latest.verified],
    }


def _describe_point(point: VerifiedPoint) -> dict[str, Any]:
    result = point.result
    failed = bool(result.rejections)
    return {
        "storage_limit": result.design.storage_limit,
        "storage_ratio": point.storage_ratio,
        "time_ratio": None if failed else point.time_ratio,
        "storage_bytes": result.storage_bytes,
        "time_ms": None if failed else result.time_ms,
        "predicted_time_ms": result.design.time_ms,
        "structures": sorted(result.design.structures),
        "queries": {
            name: {"requires": sorted(option.requires), "sql": option.sql}
            for name, option in result.design.options.items()
        },
        "latencies": {name: asdict(latency) for name, latency in result.latencies.items()},
        "rejections": _describe_rejections(result.rejections),
    }


def _describe_rejections(rejections: Iterable[Rejection]) -> list[dict[str, Any]]:
    return [asdict(rejection) for rejection in rejections]
