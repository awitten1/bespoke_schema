from datetime import date
from decimal import Decimal

from bespoke_schema.workload.sampler import Choice, DateRange, IntRange, UniformInt, sample_splits

COUNTS = {"train": 5, "check": 5, "test": 5, "practice": 5}
DATES = DateRange(("start", "end"), date(2020, 1, 1), date(2021, 1, 1), min_days=7, max_days=60)


def test_same_seed_gives_same_bindings():
    samplers = [DATES, Choice("segment", ("a", "b"))]
    assert sample_splits(samplers, COUNTS, "seed") == sample_splits(samplers, COUNTS, "seed")


def test_splits_do_not_overlap_when_the_space_is_large():
    splits = sample_splits([DATES, UniformInt("n", 1, 1000)], COUNTS, "seed")
    seen = [tuple(binding.values()) for bindings in splits.values() for binding in bindings[:5]]
    assert len(seen) == len(set(seen)) == 20


def test_tiny_spaces_repeat_instead_of_looping_forever():
    splits = sample_splits([UniformInt("n", 1, 2)], COUNTS, "seed")
    assert len(splits["test"]) == 5


def test_splits_for_checking_answers_have_edge_cases():
    splits = sample_splits([DATES], COUNTS, "seed")
    assert len(splits["train"]) == 5
    assert len(splits["check"]) == 5 + len(DATES.edge_cases())
    for split in ("check", "practice"):
        assert {"start": date(2020, 1, 1), "end": date(2021, 1, 1)} in splits[split]


def test_date_ranges_stay_in_bounds():
    for binding in sample_splits([DATES], {"train": 200}, "seed")["train"]:
        assert DATES.earliest <= binding["start"] < binding["end"] <= DATES.latest


def test_edge_cases_go_beyond_the_values_that_are_drawn():
    discount = Choice("discount", (Decimal("0.00"), Decimal("0.01"), Decimal("0.10")))
    assert {"discount": Decimal("0.11")} in discount.edge_cases()
    assert {"discount": Decimal("-0.01")} in discount.edge_cases()
    assert {"segment": ""} in Choice("segment", ("AUTO", "BUILDING")).edge_cases()
    assert {"year": 1998} in UniformInt("year", 1993, 1997).edge_cases()
    assert {"start": date(2021, 1, 1), "end": date(2020, 1, 1)} in DATES.edge_cases()
    assert {"low": 50, "high": 1} in IntRange(("low", "high"), 1, 50).edge_cases()
