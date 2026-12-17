"""Priority merge for symbolic candidates from check and cover."""

from collections.abc import Iterable

from contractlab.models import Case, Sample, Source

from .common import accepts, canonical_args, case_key


def merge_cases(
    sample: Sample,
    check_candidates: Iterable[Case],
    cover_candidates: Iterable[Case],
    limit: int,
) -> list[Case]:
    """Combine sources by arguments first, then take the highest-priority inputs."""
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be a positive integer")

    order: list[tuple[int, ...]] = []
    arguments: dict[tuple[int, ...], dict[str, int]] = {}
    sources: dict[tuple[int, ...], list[Source]] = {}
    groups = (
        ("check", check_candidates),
        ("cover", cover_candidates),
    )
    for source, candidates in groups:
        for case in candidates:
            if not accepts(sample, case.args):
                continue
            key = case_key(sample, case.args)
            if key not in arguments:
                order.append(key)
                arguments[key] = canonical_args(sample, case.args)
                sources[key] = []
            if source not in sources[key]:
                sources[key].append(source)

    return [
        Case(
            sample_id=sample.sample_id,
            variant=sample.variant,
            args=arguments[key].copy(),
            sources=tuple(sources[key]),
        )
        for key in order[:limit]
    ]
