"""Tracks database time, so that every proposer gets the same amount of it."""

from collections import Counter


class Budget:
    def __init__(self, limit_seconds: float):
        self._limit_seconds = limit_seconds
        self._spent: Counter[str] = Counter()

    def charge(self, category: str, seconds: float) -> None:
        self._spent[category] += seconds

    @property
    def spent(self) -> dict[str, float]:
        """Seconds used so far, by category."""
        return dict(self._spent)

    @property
    def remaining_seconds(self) -> float:
        return max(0.0, self._limit_seconds - sum(self._spent.values()))

    @property
    def exhausted(self) -> bool:
        return self.remaining_seconds == 0
