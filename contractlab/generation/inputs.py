"""Manual and fixed-seed random input strategies."""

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
