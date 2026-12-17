"""Manual and fixed-seed random input strategies."""

from math import prod
from random import Random

from contractlab.models import Case, Sample

from .common import append_unique


def manual_cases(sample: Sample, limit: int) -> list[Case]:
    """Read valid, unique manual inputs in their declared order."""
    result: list[Case] = []
    seen: set[tuple[int, ...]] = set()
    for args in sample.manual_cases:
        if len(result) == limit:
            break
        append_unique(sample, result, seen, args, ("manual",))
    return result


def random_cases(sample: Sample, seed: int, limit: int) -> list[Case]:
    """Sample distinct points from the closed integer domain without replacement."""
    ranges = tuple(sample.domain.values())
    widths = tuple(high - low + 1 for low, high in ranges)
    if not widths or any(width < 1 for width in widths):
        return []

    total = prod(widths)
    target = min(limit, total)
    rng = Random(seed)
    # Sampling unique mixed-radix indices avoids repeated draws near exhaustion
    # and guarantees termination even when the budget exceeds the domain size.
    result: list[Case] = []
    seen: set[tuple[int, ...]] = set()
    for index in rng.sample(range(total), target):
        args = {}
        cursor = index
        for name, (low, _high), width in zip(sample.domain, ranges, widths):
            args[name] = low + cursor % width
            cursor //= width
        append_unique(sample, result, seen, args, ("random",))
    return result
