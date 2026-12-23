"""Draws parameter values for templates.

Each sampler fills one parameter, or a pair such as the start and end of a range. Samplers also
list edge cases, which make the correctness check stricter than random values alone. Edge cases
include values the sampler never draws, because a rewritten query must work for any value.
"""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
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
        just_outside = (max(self.low - 1, 0), self.high + 1)
        far_outside = (self.low // 2, self.high * 2)
        return [{self.name: value} for value in (self.low, self.high, *just_outside, *far_outside)]


@dataclass(frozen=True)
class Choice:
    name: str
    values: tuple[Any, ...]

    def draw(self, random_source: random.Random) -> Binding:
        return {self.name: random_source.choice(self.values)}

    def edge_cases(self) -> list[Binding]:
        first, last = self.values[0], self.values[-1]
        return [{self.name: value} for value in (first, last, *_values_not_in(self.values))]


@dataclass(frozen=True)
class RowChoice:
    """Values for several parameters that belong together, such as a nation and its region."""

    names: tuple[str, ...]
    rows: tuple[tuple[Any, ...], ...]

    def draw(self, random_source: random.Random) -> Binding:
        return dict(zip(self.names, random_source.choice(self.rows), strict=True))

    def edge_cases(self) -> list[Binding]:
        first, last = self.rows[0], self.rows[-1]
        mismatched = (first[0], *last[1:])  # values that never occur together
        return [dict(zip(self.names, row, strict=True)) for row in (first, last, mismatched)]


@dataclass(frozen=True)
class DateChoice:
    """One date. `every` limits draws to the first day of a month, quarter or year."""

    name: str
    earliest: date
    latest: date
    every: str = "day"

    def draw(self, random_source: random.Random) -> Binding:
        days = (self.latest - self.earliest).days
        drawn = self.earliest + timedelta(days=random_source.randint(0, days))
        return {self.name: max(self._start_of_period(drawn), self.earliest)}

    def edge_cases(self) -> list[Binding]:
        dates = (
            self.earliest,
            self.latest,
            self.earliest + timedelta(days=10),  # usually not the start of a period
            self.earliest - timedelta(days=1000),
            self.latest + timedelta(days=1000),
        )
        return [{self.name: value} for value in dates]

    def _start_of_period(self, day: date) -> date:
        match self.every:
            case "day":
                return day
            case "month":
                return day.replace(day=1)
            case "quarter":
                return day.replace(month=(day.month - 1) // 3 * 3 + 1, day=1)
            case "year":
                return day.replace(month=1, day=1)
            case unknown:
                raise ValueError(f"Unknown period '{unknown}'")


@dataclass(frozen=True)
class IntRange:
    names: tuple[str, str]
    low: int
    high: int

    def draw(self, random_source: random.Random) -> Binding:
        ends = sorted(random_source.randint(self.low, self.high) for _ in range(2))
        return dict(zip(self.names, ends, strict=True))

    def edge_cases(self) -> list[Binding]:
        pairs = [
            (self.low, self.high),
            (self.low, self.low),
            (self.high, self.high),
            (self.high, self.low),  # start after end
            (self.high + 1, self.high + 1),  # beyond every drawn value
        ]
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
        later = (self.latest + timedelta(days=1000), self.latest + timedelta(days=1001))
        earlier = (self.earliest - timedelta(days=1001), self.earliest - timedelta(days=1000))
        reversed_range = (self.latest, self.earliest)
        return [
            dict(zip(self.names, pair, strict=True))
            for pair in (everything, single_day, later, earlier, reversed_range)
        ]


def _values_not_in(values: Sequence[Any]) -> list[Any]:
    """Values of the same type that are missing from `values`, which a query must also handle."""
    first, last = values[0], values[-1]
    if isinstance(first, str):
        return ["", "not a real value"]
    if isinstance(first, (int, float, Decimal)) and not isinstance(first, bool):
        step = (values[1] - first) if len(values) > 1 else 1
        return [last + step, first - step]
    return []


def sample_splits(
    samplers: Sequence[Sampler], counts: Mapping[Split, int], seed: str
) -> dict[Split, tuple[Binding, ...]]:
    """Draw bindings for every split, avoiding overlap between splits where possible."""
    used: list[Binding] = []
    splits: dict[Split, tuple[Binding, ...]] = {}
    for split, count in counts.items():
        random_source = random.Random(f"{seed}-{split}")
        bindings = [_draw_new(samplers, random_source, used) for _ in range(count)]
        if split in ("check", "practice"):
            bindings += _edge_case_bindings(samplers, random_source)
        splits[split] = tuple(bindings)
    return splits


def sample_independently(samplers: Sequence[Sampler], count: int, seed: str) -> list[Binding]:
    """Draw bindings without avoiding repeats, so common values show up more often."""
    random_source = random.Random(seed)
    return [_draw_all(samplers, random_source) for _ in range(count)]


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
