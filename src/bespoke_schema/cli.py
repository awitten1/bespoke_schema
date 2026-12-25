"""Command line entry point. Each command is one short function."""

import argparse
import json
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
from bespoke_schema.model.workload import Workload
from bespoke_schema.propose.base import Proposer, SearchState
from bespoke_schema.propose.from_file import FileProposer
from bespoke_schema.propose.llm import prompts
from bespoke_schema.propose.llm.claude import Claude
from bespoke_schema.propose.llm.opening_message import opening_message
from bespoke_schema.propose.llm.proposer import LlmProposer
from bespoke_schema.propose.llm.questions import Questions
from bespoke_schema.propose.llm.tools import SUBMISSION
from bespoke_schema.propose.llm.transcript import Transcript
from bespoke_schema.report import format_frontier, format_round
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


def brief(config: Config) -> None:
    """Print the instructions for a designer that works in a shell, and clear the server's logs."""
    llm = config.llm
    workload, evaluator = create_evaluator(config)
    base_bytes = sum(evaluator.evaluate_original().sizes.values())
    wipe_logs(ClickHouse(config.server, user="admin"))
    version = create_explorer(config).version
    message = opening_message(
        workload, base_bytes, llm.storage_limit, llm.max_questions, version, in_a_shell=True
    )
    print(f"{prompts.SYSTEM_PROMPT}\n{message}")


def ask(config: Config, tool: str, file: Path) -> None:
    """Answer one question from a designer that works in a shell."""
    workload, evaluator = create_evaluator(config)
    content = {"sql": file.read_text()} if tool == "run_query" else _read_design(file)
    print(_questions(config, workload).answer(tool, content, evaluator.evaluate_original()))


def score(config: Config, file: Path, name: str) -> None:
    """Build, check and measure the design in a file."""
    workload, evaluator = create_evaluator(config)
    questions = _questions(config, workload)
    proposal, problems = questions.read(_read_design(file), evaluator.evaluate_original())
    if problems:
        sys.exit("Nothing was run. The design has these problems:\n- " + "\n- ".join(problems))
    store = _create_run_store(config, name)
    budget = Budget(config.search.budget_minutes * 60)
    proposer = FileProposer(proposal)
    state, stopped_because = _run_search(config, workload, evaluator, proposer, budget, store)
    store.save_end(state, "the design in the file was measured", llm={"file": str(file)})
    _print_outcome(state, "the design in the file was measured", workload, store)


def _questions(config: Config, workload: Workload) -> Questions:
    return Questions(
        create_explorer(config),
        create_practice(config, workload),
        workload,
        config.server.databases,
        config.llm.storage_limit,
    )


def _read_design(file: Path) -> dict:
    design = json.loads(file.read_text())
    return {name: design.get(name, []) for name in SUBMISSION} | {
        "rationale": design.get("rationale", "")
    }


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


def main() -> None:
    parser = argparse.ArgumentParser(prog="bespoke-schema", description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/dev.toml"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("load", help="create the databases, users and source data")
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

    limit = {"type": float, "help": "override the limit in the config, such as 1.5"}
    brief_parser = commands.add_parser(
        "brief", help="print instructions for a designer that works in a shell, such as an agent"
    )
    brief_parser.add_argument("--storage-limit", **limit)
    ask_parser = commands.add_parser("ask", help="run the one read-only statement in a file")
    ask_parser.add_argument("file", type=Path)
    practice_parser = commands.add_parser(
        "practice", help="try out the design in a file on a sample of the data"
    )
    practice_parser.add_argument("file", type=Path)
    practice_parser.add_argument("--storage-limit", **limit)
    score_parser = commands.add_parser(
        "score", help="build, check and measure the design in a file"
    )
    score_parser.add_argument("file", type=Path)
    score_parser.add_argument("--storage-limit", **limit)
    score_parser.add_argument("--name", default="file", help="label for the saved run")

    arguments = parser.parse_args()
    config = load_config(arguments.config)
    if getattr(arguments, "storage_limit", None) is not None:
        config = replace(config, llm=replace(config.llm, storage_limit=arguments.storage_limit))
    match arguments.command:
        case "load":
            load(config)
        case "brief":
            brief(config)
        case "ask":
            ask(config, "run_query", arguments.file)
        case "practice":
            ask(config, "practice_run", arguments.file)
        case "score":
            score(config, arguments.file, arguments.name)
        case "interrogate":
            given = {
                name: getattr(arguments, name)
                for name in ("model", "effort", "storage_limit", "max_questions")
                if getattr(arguments, name) is not None
            }
            config = replace(config, llm=replace(config.llm, **given))
            interrogate(config, arguments.name)


if __name__ == "__main__":
    main()
