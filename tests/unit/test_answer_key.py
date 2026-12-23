"""The evaluator's own decisions, with the database replaced by fakes."""

from contextlib import contextmanager
from dataclasses import replace

from examples import WORKLOAD, option, view

from bespoke_schema.engine.names import fill_names
from bespoke_schema.evaluate.builder import Deployment
from bespoke_schema.evaluate.evaluator import Evaluator
from bespoke_schema.model.results import Design, Latency
from bespoke_schema.search import original_design

BINDING = {"x": 1}
TEMPLATES = {
    name: replace(template, bindings={"train": (BINDING,), "check": (BINDING,)})
    for name, template in WORKLOAD.templates.items()
}
SOURCE_NAMES = {name: f"source.{name}" for name in WORKLOAD.base_tables}


class FakeBuilder:
    source_names = SOURCE_NAMES

    def original_sizes(self):
        return {name: 1000 for name in SOURCE_NAMES}

    @contextmanager
    def deployed(self, structures):
        built = {structure.name: f"scratch.{structure.name}" for structure in structures}
        yield Deployment({**SOURCE_NAMES, **built}, {name: 10 for name in built})


class RecordingChecker:
    def __init__(self):
        self.checked = []

    def find_mismatch(self, template, bound_sql, bindings):
        self.checked.append(bound_sql)
        return None


class FakeMeasurer:
    def measure(self, bound_sql, bindings):
        return Latency(5.0, 1, 1)


class NoCache:
    def path_for(self, *inputs):
        return None

    def read(self, path):
        return None

    def write(self, path, evaluation):
        pass


def test_the_original_queries_are_timed_but_never_checked_against_themselves():
    checker = RecordingChecker()
    workload = replace(WORKLOAD, templates=TEMPLATES)
    evaluator = Evaluator(workload, FakeBuilder(), checker, FakeMeasurer(), NoCache())

    pool = evaluator.evaluate_original()
    original = original_design(pool)
    assert evaluator.verify(original, pool.structures, "train").time_ms == 10.0
    assert checker.checked == []

    reads_view = option("totals", "v", sql="SELECT x FROM {{v}}")
    design = Design(original.structures | {"v"}, {**original.options, "totals": reads_view})
    known = {**pool.structures, "v": view("v")}
    assert evaluator.verify(design, known, "train").rejections == ()
    assert checker.checked == [fill_names(reads_view.sql, {"v": "scratch.v"})]
