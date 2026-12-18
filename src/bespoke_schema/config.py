"""Typed settings, loaded from one TOML file.

Passwords come from environment variables. The defaults suit the local Docker server, which
only accepts connections from this machine.
"""

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ServerConfig:
    host: str
    port: int
    source_database: str
    scratch_database: str
    practice_database: str

    @property
    def databases(self) -> tuple[str, str, str]:
        return self.source_database, self.scratch_database, self.practice_database


@dataclass(frozen=True)
class WorkloadConfig:
    directory: Path
    scale_factor: float
    data_directory: Path
    practice_fraction: float
    query_history_runs: int


@dataclass(frozen=True)
class SampleCounts:
    train: int
    check: int
    test: int
    practice: int


@dataclass(frozen=True)
class MeasurementConfig:
    repeats: int
    max_threads: int
    timeout_seconds: int


@dataclass(frozen=True)
class SearchConfig:
    budget_minutes: float
    max_rounds: int
    verify_per_round: int
    runs_directory: Path


@dataclass(frozen=True)
class TokenPrices:
    """Dollars per million tokens. Some models charge more when the whole prompt is long."""

    input: float
    cache_write: float
    cache_read: float
    output: float
    long_prompt_tokens: int | None = None  # longer prompts than this cost more
    long_prompt_multiplier: float = 1.0


@dataclass(frozen=True)
class LlmConfig:
    model: str
    effort: str
    max_output_tokens: int
    max_questions: int
    max_question_minutes: float
    max_dollars: float
    storage_limit: float  # relative to the base tables, such as 1.25
    prices: Mapping[str, TokenPrices]  # keyed by model


@dataclass(frozen=True)
class Config:
    server: ServerConfig
    workload: WorkloadConfig
    samples: SampleCounts
    measurement: MeasurementConfig
    search: SearchConfig
    llm: LlmConfig


def load_config(path: Path) -> Config:
    settings = tomllib.loads(path.read_text())
    workload = settings["workload"]
    search = settings["search"]
    llm = settings["llm"]
    return Config(
        server=ServerConfig(**settings["server"]),
        workload=WorkloadConfig(
            directory=Path(workload["directory"]),
            scale_factor=float(workload["scale_factor"]),
            data_directory=Path(workload["data_directory"]),
            practice_fraction=workload["practice_fraction"],
            query_history_runs=workload["query_history_runs"],
        ),
        samples=SampleCounts(**settings["samples"]),
        measurement=MeasurementConfig(**settings["measurement"]),
        search=SearchConfig(**search | {"runs_directory": Path(search["runs_directory"])}),
        llm=LlmConfig(
            **llm | {"prices": {model: TokenPrices(**p) for model, p in llm["prices"].items()}}
        ),
    )


def password_for(user: str) -> str:
    """Read e.g. CLICKHOUSE_BUILDER_PASSWORD, falling back to the user's own name."""
    return os.environ.get(f"CLICKHOUSE_{user.upper()}_PASSWORD", user)
