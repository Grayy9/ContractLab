"""Input generation entry points for ContractLab."""

from time import perf_counter

from contractlab.models import GenerationResult, Sample, Strategy

from .common import validate_request
from .inputs import manual_cases


def generate(
    sample: Sample, strategy: Strategy, seed: int, limit: int
) -> GenerationResult:
    """Generate a bounded, ordered list of unique cases for one sample."""
    validate_request(strategy, seed, limit)
    started = perf_counter()
    if strategy == "manual":
        cases = manual_cases(sample, limit)
    elif strategy == "random":
        raise NotImplementedError("random input strategy is not implemented yet")
    else:
        raise NotImplementedError("symbolic input strategy is not implemented yet")
    return GenerationResult(cases=cases, elapsed_s=perf_counter() - started)


__all__ = ["generate"]
