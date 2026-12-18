"""Results: what we learn by evaluating structures, options and whole designs."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from bespoke_schema.model.query_option import QueryOption
from bespoke_schema.model.structure import Structure


@dataclass(frozen=True)
class Latency:
    """Average cost of a query over its sampled parameter values."""

    milliseconds: float
    rows_read: float
    bytes_read: float


@dataclass(frozen=True)
class MeasuredOption:
    option: QueryOption
    latency: Latency


@dataclass(frozen=True)
class Rejection:
    """Something that was proposed but cannot be used, and why."""

    subject: str
    reason: str


@dataclass(frozen=True)
class Evaluation:
    """Everything learned from one proposal."""

    sizes: Mapping[str, int] = field(default_factory=dict)  # bytes, keyed by structure name
    options: tuple[MeasuredOption, ...] = ()
    rejections: tuple[Rejection, ...] = ()
    seconds: float = 0.0  # time spent building, checking and measuring


@dataclass(frozen=True)
class Pool:
    """All usable structures and options found so far. The selector picks designs from it."""

    structures: Mapping[str, Structure]
    sizes: Mapping[str, int]
    options: tuple[MeasuredOption, ...]

    def with_evaluation(self, structures: tuple[Structure, ...], evaluation: Evaluation) -> "Pool":
        measured = {s.name: s for s in structures if s.name in evaluation.sizes}
        return Pool(
            structures={**self.structures, **measured},
            sizes={**self.sizes, **evaluation.sizes},
            options=self.options + evaluation.options,
        )


@dataclass(frozen=True)
class Design:
    """A complete answer: which structures to keep, and which query answers each template.

    The solver predicts what its designs cost. A proposer's own designs have a storage limit
    instead, which is the size they were meant to fit.
    """

    structures: frozenset[str]  # includes every base table
    options: Mapping[str, QueryOption]  # keyed by template name
    storage_bytes: int | None = None  # predicted
    time_ms: float | None = None  # predicted weighted total over templates
    storage_limit: float | None = None  # relative to the base tables, such as 1.25

    @property
    def key(self) -> tuple:
        """Identifies a design by what it contains, ignoring its measurements."""
        return self.structures, frozenset(self.options.values())


@dataclass(frozen=True)
class VerifiedDesign:
    """A design that was built in full, with its actual cost next to its predicted cost."""

    design: Design
    storage_bytes: int
    latencies: Mapping[str, Latency]
    time_ms: float  # infinite if any query failed, so a broken design can never look fast
    rejections: tuple[Rejection, ...] = ()
    seconds: float = 0.0  # time spent building, checking and measuring


@dataclass(frozen=True)
class VerifiedPoint:
    """A verified design's place on the tradeoff curve, relative to the original design."""

    result: VerifiedDesign
    storage_ratio: float
    time_ratio: float

    @classmethod
    def compare(cls, result: VerifiedDesign, original: VerifiedDesign) -> "VerifiedPoint":
        """`original` should be measured at about the same time, because timings drift."""
        return cls(
            result=result,
            storage_ratio=result.storage_bytes / original.storage_bytes,
            time_ratio=result.time_ms / original.time_ms,
        )

    @property
    def ratios(self) -> tuple[float, float]:
        return self.storage_ratio, self.time_ratio
