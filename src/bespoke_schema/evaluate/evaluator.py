"""Runs build, check and measure for a proposal, and later for complete designs."""

import math
import time
from collections.abc import Mapping, Sequence

from bespoke_schema.engine.client import EngineError
from bespoke_schema.engine.names import referenced_tables
from bespoke_schema.evaluate.builder import Builder, Deployment
from bespoke_schema.evaluate.cache import EvaluationCache
from bespoke_schema.evaluate.checker import Checker
from bespoke_schema.evaluate.measurer import Measurer
from bespoke_schema.evaluate.planner import group_by_build, options_to_measure
from bespoke_schema.model.proposal import Proposal
from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.results import (
    Design,
    Evaluation,
    Latency,
    MeasuredOption,
    Pool,
    Rejection,
    VerifiedDesign,
)
from bespoke_schema.model.structure import Structure, Table, with_hosts
from bespoke_schema.model.workload import Split, Workload


class Evaluator:
    def __init__(
        self,
        workload: Workload,
        builder: Builder,
        checker: Checker,
        measurer: Measurer,
        cache: EvaluationCache,
    ):
        self._workload = workload
        self._builder = builder
        self._checker = checker
        self._measurer = measurer
        self._cache = cache

    def evaluate_original(self) -> Pool:
        """Measure the untouched tables and queries. Every search starts from this pool."""
        options = [
            QueryOption(template.name, template.sql, referenced_tables(template.sql))
            for template in self._workload.templates.values()
        ]
        evaluation = self._evaluate_group((), options)
        if evaluation.rejections:
            raise RuntimeError(f"The original queries must work: {evaluation.rejections}")
        return Pool(
            structures=dict(self._workload.base_tables),
            sizes=self._builder.original_sizes(),
            options=evaluation.options,
        )

    def evaluate(self, proposal: Proposal, pool: Pool) -> Evaluation:
        """Measure every structure and option in a proposal that passed validation."""
        known = {**pool.structures, **{s.name: s for s in proposal.structures}}
        earlier_options = [measured.option for measured in pool.options]
        options = options_to_measure(proposal, self._workload, known, earlier_options)
        evaluations = [
            self._evaluate_group(self._to_build(names, known), group)
            for names, group in group_by_build(options, known).items()
        ]
        return _combine(evaluations)

    def verify(
        self, design: Design, known: Mapping[str, Structure], split: Split
    ) -> VerifiedDesign:
        """Build a complete design, because structures measured separately can interact."""
        started = time.perf_counter()
        structures = self._to_build(with_hosts(design.structures, known), known)
        latencies: dict[str, Latency] = {}
        rejections: list[Rejection] = []
        with self._builder.deployed(structures) as deployment:
            for name, option in design.options.items():
                try:
                    latencies[name] = self._check_and_measure(option, deployment, split)
                except (EngineError, WrongResult) as error:
                    rejections.append(Rejection(name, str(error)))
            storage_bytes = self._storage_bytes(design, deployment)
        return VerifiedDesign(
            design=design,
            storage_bytes=storage_bytes,
            latencies=latencies,
            time_ms=self._total_time(latencies) if not rejections else math.inf,
            rejections=tuple(rejections),
            seconds=time.perf_counter() - started,
        )

    def _evaluate_group(
        self, structures: Sequence[Structure], options: Sequence[QueryOption]
    ) -> Evaluation:
        """Evaluate options that share one build, or reuse an earlier result."""
        bindings = {o.template: self._workload.templates[o.template].bindings for o in options}
        path = self._cache.path_for(list(structures), list(options), bindings)
        if cached := self._cache.read(path):
            return cached

        started = time.perf_counter()
        label = ", ".join(s.name for s in structures) or "original design"
        try:
            with self._builder.deployed(structures) as deployment:
                self._check_layouts(structures, deployment)
                measured, rejections = self._measure_options(options, deployment, label)
                sizes = dict(deployment.sizes)
        except (EngineError, WrongResult) as error:
            sizes, measured, rejections = {}, [], [Rejection(label, str(error))]

        evaluation = Evaluation(
            sizes=sizes,
            options=tuple(measured),
            rejections=tuple(rejections),
            seconds=time.perf_counter() - started,
        )
        self._cache.write(path, evaluation)
        return evaluation

    def _measure_options(
        self, options: Sequence[QueryOption], deployment: Deployment, label: str
    ) -> tuple[list[MeasuredOption], list[Rejection]]:
        measured, rejections = [], []
        for option in options:
            try:
                latency = self._check_and_measure(option, deployment, "train")
                measured.append(MeasuredOption(option, latency))
            except (EngineError, WrongResult) as error:
                rejections.append(Rejection(f"{option.template} using {label}", str(error)))
        return measured, rejections

    def _check_and_measure(
        self, option: QueryOption, deployment: Deployment, split: Split
    ) -> Latency:
        template = self._workload.templates[option.template]
        sql = deployment.bind(option.sql)
        to_check = (*template.bindings["check"], *template.bindings[split])
        if mismatch := self._checker.find_mismatch(template, sql, to_check):
            raise WrongResult(mismatch)
        return self._measurer.measure(sql, template.bindings[split])

    def _check_layouts(self, structures: Sequence[Structure], deployment: Deployment) -> None:
        for structure in structures:
            if isinstance(structure, Table) and structure.replaces:
                full_name = deployment.table_names[structure.replaces]
                if problem := self._checker.find_layout_problem(structure, full_name):
                    raise WrongResult(f"{structure.name}: {problem}")

    def _to_build(self, names: frozenset[str], known: Mapping[str, Structure]) -> list[Structure]:
        """Original tables already exist, so only the others need building."""
        return [known[name] for name in sorted(names) if name not in self._workload.base_tables]

    def _total_time(self, latencies: Mapping[str, Latency]) -> float:
        templates = self._workload.templates
        return sum(templates[name].weight * lat.milliseconds for name, lat in latencies.items())

    def _storage_bytes(self, design: Design, deployment: Deployment) -> int:
        original_sizes = self._builder.original_sizes()
        kept_originals = design.structures & set(original_sizes)
        return sum(deployment.sizes.values()) + sum(original_sizes[n] for n in kept_originals)


class WrongResult(Exception):
    """A structure or query did not reproduce the original data or answers."""


def _combine(evaluations: Sequence[Evaluation]) -> Evaluation:
    sizes: dict[str, int] = {}
    for evaluation in evaluations:
        sizes.update(evaluation.sizes)
    return Evaluation(
        sizes=sizes,
        options=tuple(option for e in evaluations for option in e.options),
        rejections=tuple(rejection for e in evaluations for rejection in e.rejections),
        seconds=sum(e.seconds for e in evaluations),
    )
