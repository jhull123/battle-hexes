"""Uniform rank selection over ordered objective quota vectors."""

from collections.abc import Callable
from dataclasses import dataclass
from math import comb

from .quota_balance import balanced_quota_bounds

QuotaVector = tuple[int, ...]
BoundedDraw = Callable[[int], int]


def sample_objective_quotas(
    unit_count: int,
    objective_count: int,
    balanced_probability: int | float,
    draw: BoundedDraw,
    *,
    fixed_counts: tuple[int, ...] = (),
) -> QuotaVector:
    """Draw a family, then unrank a uniform member without materializing it."""
    if objective_count == 0:
        return ()

    minimum, maximum = balanced_quota_bounds(
        unit_count, fixed_counts or (0,) * objective_count,
    )
    space = _QuotaSpace(unit_count, minimum, maximum)
    total, balanced_count = space.suffix_counts(unit_count, objective_count)
    unbalanced_count = total - balanced_count
    balanced = _choose_balanced(balanced_probability, unbalanced_count, draw)
    family_count = balanced_count if balanced else unbalanced_count
    rank = draw(family_count) if family_count > 1 else 0
    return space.unrank(balanced, rank)


def _choose_balanced(
    probability: int | float, unbalanced_count: int, draw: BoundedDraw,
) -> bool:
    if unbalanced_count == 0 or probability == 1:
        return True
    if probability == 0:
        return False
    numerator, denominator = probability.as_integer_ratio()
    return draw(denominator) < numerator


@dataclass(frozen=True)
class _QuotaSpace:
    units: int
    minimum: QuotaVector
    maximum: QuotaVector

    def suffix_counts(self, units: int, objectives: int) -> tuple[int, int]:
        """Count all suffixes and those compatible with a balanced prefix."""
        total = comb(units + objectives - 1, objectives - 1)
        lower = sum(self.minimum[-objectives:])
        extras = units - lower
        extra_slots = sum(self.maximum[-objectives:]) - lower
        balanced = (
            comb(extra_slots, extras) if 0 <= extras <= extra_slots else 0
        )
        return total, balanced

    def unrank(self, balanced: bool, rank: int) -> QuotaVector:
        remaining = self.units
        prefix_is_balanced = True
        quotas = []
        for index in range(len(self.minimum) - 1):
            quota, rank, prefix_is_balanced = self._next_quota(
                remaining, index, balanced, rank, prefix_is_balanced,
            )
            quotas.append(quota)
            remaining -= quota
        return (*quotas, remaining)

    def _next_quota(
        self, remaining: int, index: int, balanced: bool,
        rank: int, prefix_is_balanced: bool,
    ) -> tuple[int, int, bool]:
        lower, upper = self.minimum[index], self.maximum[index]
        candidates = (
            range(lower, min(remaining, upper) + 1)
            if balanced else range(remaining + 1)
        )
        for quota in candidates:
            valid_prefix = prefix_is_balanced and lower <= quota <= upper
            total, even = self.suffix_counts(
                remaining - quota, len(self.minimum) - index - 1,
            )
            if not valid_prefix:
                even = 0
            count = even if balanced else total - even
            if rank < count:
                return quota, rank, valid_prefix
            rank -= count
        raise AssertionError("Quota rank out of range")
