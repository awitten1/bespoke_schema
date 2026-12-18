"""Command line entry point. Each command is one short function."""

import argparse
import sys
from dataclasses import asdict, replace
from pathlib import Path

from bespoke_schema.budget import Budget
from bespoke_schema.config import Config, load_config
from bespoke_schema.engine.client import ClickHouse
from bespoke_schema.engine.logs import wipe_logs
from bespoke_schema.engine.setup import create_databases_and_users
from bespoke_schema.evaluate.evaluator import Evaluator
from bespoke_schema.evaluate.setup import create_evaluator, create_explorer, create_practice
from bespoke_schema.evaluate.validator import find_problems
from bespoke_schema.model.proposal import read_proposal
from bespoke_schema.model.results import VerifiedPoint
from bespoke_schema.model.workload import Workload
from bespoke_schema.optimize.frontier import hypervolume, solve_frontier
from bespoke_schema.optimize.selector import original_design
from bespoke_schema.propose.base import Proposer, SearchState
from bespoke_schema.propose.llm.claude import Claude
from bespoke_schema.propose.llm.opening_message import opening_message
from bespoke_schema.propose.llm.proposer import LlmProposer
from bespoke_schema.propose.llm.questions import Questions
from bespoke_schema.propose.llm.transcript import Transcript
from bespoke_schema.propose.scripted import ScriptedProposer
from bespoke_schema.report import (
    format_frontier,
    format_options,
    format_rejections,
    format_round,
)
from bespoke_schema.run_store import RunStore
from bespoke_schema.search import Search
from bespoke_schema.workload.data_loader import (
    load_practice_data,
    load_query_history,
    load_source_data,
)


def load(config: Config) -> None:
    """Create the databases, users and source data."""
    admin = ClickHouse(config.server, user="admin")
    create_databases_and_users(admin, config.server)
    for table, rows in load_source_data(admin, config).items():
        print(f"{table:<12}{rows:>14,} rows")
    load_practice_data(admin, config)
    load_query_history(admin, config)


def evaluate(config: Config, proposal_path: Path) -> None:
    """Evaluate one handwritten proposal and print its tradeoff curve."""
    workload, evaluator = create_evaluator(config)
    proposal = read_proposal(proposal_path)
    databases = config.server.databases
    if problems := find_problems(proposal, workload, earlier={}, private_databases=databases):
        sys.exit("The proposal is invalid:\n- " + "\n- ".join(problems))

    original_pool = evaluator.evaluate_original()
    evaluation = evaluator.evaluate(proposal, original_pool)
    pool = original_pool.with_evaluation(proposal.structures, evaluation)
    print(format_options(pool.options))
    print(format_rejections(evaluation.rejections))

    original = evaluator.verify(original_design(original_pool, workload), pool.structures, "train")
    points = [
        VerifiedPoint.compare(evaluator.verify(design, pool.structures, "train"), original)
        for design in solve_frontier(pool, workload)
    ]
    print(format_frontier(points, workload.base_tables))
    print(f"\nHypervolume: {hypervolume(point.ratios for point in points):.3f}")


def search(config: Config, proposal_paths: list[Path], name: str) -> None:
    """Run the search loop with handwritten proposals, one per round."""
    proposer = ScriptedProposer([read_proposal(path) for path in proposal_paths])
    workload, evaluator = create_evaluator(config)
    store = _create_run_store(config, name)
    budget = Budget(config.search.budget_minutes * 60)
    state, stopped_because = _run_search(config, workload, evaluator, proposer, budget, store)
    store.save_end(state, stopped_because)
    _print_outcome(state, stopped_because, workload, store)


def interrogate(config: Config, name: str) -> None:
    """Let a language model question the database and submit a design, then measure it."""
    llm = config.llm
    print(
        f"Calling {llm.model} at {llm.effort} effort, for a {llm.storage_limit:g}x storage limit."
    )
    print(f"This costs money, up to about ${llm.max_dollars:.2f}.", flush=True)

    workload, evaluator = create_evaluator(config)
    store = _create_run_store(config, name)
    budget = Budget(config.search.budget_minutes * 60)
    admin = ClickHouse(config.server, user="admin")
    explorer = create_explorer(config)
    practice = create_practice(config, workload)
    base_bytes = sum(evaluator.evaluate_original().sizes.values())
    proposer = LlmProposer(
        claude=Claude(llm),
        questions=Questions(
            explorer, practice, workload, config.server.databases, llm.storage_limit
        ),
        settings=llm,
        opening_message=opening_message(
            workload, base_bytes, llm.storage_limit, llm.max_questions, explorer.version
        ),
        budget=budget,
        transcript=Transcript(store.directory / "transcript.jsonl"),
        wipe_logs=lambda: wipe_logs(admin),
    )
    state, stopped_because = _run_search(config, workload, evaluator, proposer, budget, store)
    store.save_end(state, stopped_because, llm=asdict(proposer.summary))
    _print_outcome(state, stopped_because, workload, store)
    summary = proposer.summary
    print(
        f"The model {summary.outcome}, after {summary.questions} questions. "
        f"Cost: ${summary.dollars:.2f}"
    )


def _create_run_store(config: Config, name: str) -> RunStore:
    version = ClickHouse(config.server, user="builder").version
    details = {"clickhouse_version": version, "config": asdict(config)}
    return RunStore(config.search.runs_directory, name, details)


def _run_search(
    config: Config,
    workload: Workload,
    evaluator: Evaluator,
    proposer: Proposer,
    budget: Budget,
    store: RunStore,
) -> tuple[SearchState, str]:
    def after_round(state: SearchState) -> None:
        store.save_round(state)
        print(format_round(state), flush=True)

    loop = Search(workload, evaluator, config.search, config.server.databases, budget)
    return loop.run(proposer, after_round)


def _print_outcome(
    state: SearchState, stopped_because: str, workload: Workload, store: RunStore
) -> None:
    print(f"\nStopped because {stopped_because}.\n")
    print(format_frontier(state.frontier, workload.base_tables))
    print(f"\nHypervolume: {state.hypervolume:.3f}\nSaved to {store.directory}")


def noise(config: Config, runs: int) -> None:
    """Measure the original design repeatedly. Smaller differences than this are not real."""
    workload, evaluator = create_evaluator(config)
    original_pool = evaluator.evaluate_original()
    design = original_design(original_pool, workload)
    times = [
        evaluator.verify(design, original_pool.structures, "train").time_ms for _ in range(runs)
    ]
    spread = (max(times) - min(times)) / min(times)
    print("Total time per run: " + ", ".join(f"{time:.2f} ms" for time in times))
    print(f"Spread: {spread:.1%}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="bespoke-schema", description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/dev.toml"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("load", help="create the databases, users and source data")
    evaluate_parser = commands.add_parser("evaluate", help="evaluate a handwritten proposal")
    evaluate_parser.add_argument("proposal", type=Path)
    search_parser = commands.add_parser("search", help="search, using one proposal per round")
    search_parser.add_argument("proposals", type=Path, nargs="+")
    search_parser.add_argument("--name", default="scripted", help="label for the saved run")
    interrogate_parser = commands.add_parser(
        "interrogate",
        help="let a language model question the database, then submit a design (costs money)",
    )
    interrogate_parser.add_argument("--model", help="override the model in the config")
    interrogate_parser.add_argument("--effort", help="override the effort in the config")
    interrogate_parser.add_argument(
        "--storage-limit", type=float, help="override the limit in the config, such as 1.5"
    )
    interrogate_parser.add_argument(
        "--questions", type=int, dest="max_questions", help="override the limit in the config"
    )
    interrogate_parser.add_argument("--name", default="llm", help="label for the saved run")
    noise_parser = commands.add_parser("noise", help="measure how much timings vary")
    noise_parser.add_argument("--runs", type=int, default=5)

    arguments = parser.parse_args()
    config = load_config(arguments.config)
    match arguments.command:
        case "load":
            load(config)
        case "evaluate":
            evaluate(config, arguments.proposal)
        case "search":
            search(config, arguments.proposals, arguments.name)
        case "interrogate":
            given = {
                name: getattr(arguments, name)
                for name in ("model", "effort", "storage_limit", "max_questions")
                if getattr(arguments, name) is not None
            }
            config = replace(config, llm=replace(config.llm, **given))
            interrogate(config, arguments.name)
        case "noise":
            noise(config, arguments.runs)


if __name__ == "__main__":
    main()
