"""Shared validation and case construction for input strategies."""

from collections.abc import Iterable, Mapping

from contractlab.models import Arguments, Case, Sample, Source, Strategy

STRATEGIES = ("manual", "random", "symbolic")


def validate_request(strategy: Strategy, seed: int, limit: int) -> None:
    """Reject requests that cannot be interpreted by any strategy."""
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy!r}")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be a positive integer")


def accepts(sample: Sample, args: object) -> bool:
    """Treat malformed candidate mappings as rejected rather than as tool errors."""
    if not isinstance(args, Mapping):
        return False
    try:
        return sample.accepts(args)  # type: ignore[arg-type]
    except (AttributeError, TypeError):
        return False


def canonical_args(sample: Sample, args: Mapping[str, int]) -> Arguments:
    """Copy a valid mapping into the stable key order declared by the sample."""
    return {name: args[name] for name in sample.domain}


def case_key(sample: Sample, args: Mapping[str, int]) -> tuple[int, ...]:
    """Return a hashable identity independent of dictionary insertion order."""
    return tuple(args[name] for name in sample.domain)


def make_case(
    sample: Sample, args: Mapping[str, int], sources: Iterable[Source]
) -> Case:
    return Case(
        sample_id=sample.sample_id,
        variant=sample.variant,
        args=canonical_args(sample, args),
        sources=tuple(sources),
    )


def append_unique(
    sample: Sample,
    result: list[Case],
    seen: set[tuple[int, ...]],
    args: object,
    sources: Iterable[Source],
) -> bool:
    """Validate, normalize, and deduplicate a candidate, preserving its source."""
    if not accepts(sample, args):
        return False
    values = args  # type: ignore[assignment]
    key = case_key(sample, values)
    if key in seen:
        return False
    seen.add(key)
    result.append(make_case(sample, values, sources))
    return True
