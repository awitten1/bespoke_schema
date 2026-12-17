"""Draws parameter values for templates.

Each sampler fills one parameter, or a pair such as the start and end of a range. Samplers also
list edge cases, which make the correctness check stricter than random values alone.
"""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Protocol

from bespoke_schema.model.workload import Binding, Split

# If the parameter space is tiny, we eventually have to accept a repeated binding.
MAX_ATTEMPTS_FOR_NEW_BINDING = 50


class Sampler(Protocol):
    def draw(self, random_source: random.Random) -> Binding: ...

    def edge_cases(self) -> list[Binding]: ...


@dataclass(frozen=True)
class UniformInt:
    name: str
    low: int
    high: int

    def draw(self, random_source: random.Random) -> Binding:
        return {self.name: random_source.randint(self.low, self.high)}

    def edge_cases(self) -> list[Binding]:
        return [{self.name: self.low}, {self.name: self.high}]


@dataclass(frozen=True)
class Choice:
    name: str
    values: tuple[Any, ...]

    def draw(self, random_source: random.Random) -> Binding:
        return {self.name: random_source.choice(self.values)}

    def edge_cases(self) -> list[Binding]:
        return [{self.name: self.values[0]}, {self.name: self.values[-1]}]


@dataclass(frozen=True)
class IntRange:
    names: tuple[str, str]
    low: int
    high: int

    def draw(self, random_source: random.Random) -> Binding:
        ends = sorted(random_source.randint(self.low, self.high) for _ in range(2))
        return dict(zip(self.names, ends, strict=True))

    def edge_cases(self) -> list[Binding]:
        pairs = [(self.low, self.high), (self.low, self.low), (self.high, self.high)]
        return [dict(zip(self.names, pair, strict=True)) for pair in pairs]


@dataclass(frozen=True)
class DateRange:
    names: tuple[str, str]
    earliest: date
    latest: date
    min_days: int
    max_days: int

    def draw(self, random_source: random.Random) -> Binding:
        days = random_source.randint(self.min_days, self.max_days)
        last_start = (self.latest - self.earliest).days - days
        start = self.earliest + timedelta(days=random_source.randint(0, last_start))
        return dict(zip(self.names, (start, start + timedelta(days=days)), strict=True))

    def edge_cases(self) -> list[Binding]:
        everything = (self.earliest, self.latest)
        single_day = (self.earliest, self.earliest)
        nothing = (self.latest + timedelta(days=1000), self.latest + timedelta(days=1001))
        return [
            dict(zip(self.names, pair, strict=True)) for pair in (everything, single_day, nothing)
        ]


def sample_splits(
    samplers: Sequence[Sampler], counts: Mapping[Split, int], seed: str
) -> dict[Split, tuple[Binding, ...]]:
    """Draw bindings for every split, avoiding overlap between splits where possible."""
    used: list[Binding] = []
    splits: dict[Split, tuple[Binding, ...]] = {}
    for split, count in counts.items():
        random_source = random.Random(f"{seed}-{split}")
        bindings = [_draw_new(samplers, random_source, used) for _ in range(count)]
        if split == "check":
            bindings += _edge_case_bindings(samplers, random_source)
        splits[split] = tuple(bindings)
    return splits


def _draw_new(
    samplers: Sequence[Sampler], random_source: random.Random, used: list[Binding]
) -> Binding:
    for _ in range(MAX_ATTEMPTS_FOR_NEW_BINDING):
        binding = _draw_all(samplers, random_source)
        if binding not in used:
            break
    used.append(binding)
    return binding


def _edge_case_bindings(samplers: Sequence[Sampler], random_source: random.Random) -> list[Binding]:
    """Pair each sampler's edge cases with random values for the other parameters."""
    return [
        {**_draw_all(samplers, random_source), **edge_case}
        for sampler in samplers
        for edge_case in sampler.edge_cases()
    ]


def _draw_all(samplers: Sequence[Sampler], random_source: random.Random) -> Binding:
    binding: dict[str, Any] = {}
    for sampler in samplers:
        binding.update(sampler.draw(random_source))
    return binding
