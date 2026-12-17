"""Input generation entry points for ContractLab."""

from time import perf_counter

from contractlab.models import Diagnostic, GenerationResult, Sample, Strategy

from .check import check_cases
from .common import validate_request
from .cover import ToolCandidates, cover_cases
from .inputs import manual_cases, random_cases
from .merge import merge_cases


def _call_tool(tool: str, invoke) -> ToolCandidates:
    try:
        return invoke()
    except TimeoutError as error:
        message = f"异常: TimeoutError: {error}"
        return ToolCandidates(diagnostics=[Diagnostic(tool, "timeout", message)])
    except Exception as error:
        message = f"异常: {type(error).__name__}: {error}"
    return ToolCandidates(diagnostics=[Diagnostic(tool, "error", message)])


def generate(
    sample: Sample, strategy: Strategy, seed: int, limit: int
) -> GenerationResult:
    """Generate a bounded, ordered list of unique cases for one sample."""
    validate_request(strategy, seed, limit)
    started = perf_counter()
    if strategy == "manual":
        cases = manual_cases(sample, limit)
    elif strategy == "random":
        cases = random_cases(sample, seed, limit)
    else:
        checked = _call_tool("check", lambda: check_cases(sample))
        covered = _call_tool("cover", lambda: cover_cases(sample))
        cases = merge_cases(sample, checked.cases, covered.cases, limit)
        return GenerationResult(
            cases=cases,
            diagnostics=[*checked.diagnostics, *covered.diagnostics],
            elapsed_s=perf_counter() - started,
        )
    return GenerationResult(cases=cases, elapsed_s=perf_counter() - started)


__all__ = ["generate"]
