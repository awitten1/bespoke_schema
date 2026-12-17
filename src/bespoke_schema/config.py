"""Typed settings, loaded from one TOML file.

Passwords come from environment variables. The defaults suit the local Docker server, which
only accepts connections from this machine.
"""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ServerConfig:
    host: str
    port: int
    source_database: str
    scratch_database: str


@dataclass(frozen=True)
class WorkloadConfig:
    directory: Path
    scale_factor: float
    data_directory: Path


@dataclass(frozen=True)
class SampleCounts:
    train: int
    check: int
    test: int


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
class Config:
    server: ServerConfig
    workload: WorkloadConfig
    samples: SampleCounts
    measurement: MeasurementConfig
    search: SearchConfig


def load_config(path: Path) -> Config:
    settings = tomllib.loads(path.read_text())
    workload = settings["workload"]
    search = settings["search"]
    return Config(
        server=ServerConfig(**settings["server"]),
        workload=WorkloadConfig(
            directory=Path(workload["directory"]),
            scale_factor=float(workload["scale_factor"]),
            data_directory=Path(workload["data_directory"]),
        ),
        samples=SampleCounts(**settings["samples"]),
        measurement=MeasurementConfig(**settings["measurement"]),
        search=SearchConfig(**search | {"runs_directory": Path(search["runs_directory"])}),
    )


def password_for(user: str) -> str:
    """Read e.g. CLICKHOUSE_BUILDER_PASSWORD, falling back to the user's own name."""
    return os.environ.get(f"CLICKHOUSE_{user.upper()}_PASSWORD", user)
