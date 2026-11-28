"""Mobile quota bounds for balancing alongside fixed defenders."""

from bisect import bisect_right


def balanced_quota_bounds(
    mobile_count: int, fixed_counts: tuple[int, ...],
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Level the lowest stacks first; never move a fixed defender."""
    # Find the highest common floor we can reach, ignoring objectives that
    # already exceed it. Any leftover units go to distinct stacks at the floor.
    def cost(level: int) -> int:
        return sum(max(0, level - count) for count in fixed_counts)

    lowest = min(fixed_counts)
    levels = range(lowest, lowest + mobile_count + 1)
    floor = levels[bisect_right(levels, mobile_count, key=cost) - 1]
    minimum = tuple(max(0, floor - count) for count in fixed_counts)
    maximum = tuple(
        quota + (count <= floor)
        for quota, count in zip(minimum, fixed_counts, strict=True)
    )
    return minimum, maximum
