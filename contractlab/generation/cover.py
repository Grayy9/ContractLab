"""CrossHair cover invocation and argument-dictionary parsing."""

import ast
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
import sys

from contractlab.models import Case, Diagnostic, Sample

from .common import accepts, append_unique
from .process import PROCESS_TIMEOUT_S, run_command

CONDITION_TIMEOUT_S = 2


@dataclass
class ToolCandidates:
    cases: list[Case] = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)


def cover_command(sample: Sample) -> list[str]:
    return [
        sys.executable,
        "-X",
        "utf8",
        "-m",
        "crosshair",
        "cover",
        "--example_output_format",
        "arg_dictionary",
        "--per_condition_timeout",
        str(CONDITION_TIMEOUT_S),
        sample.target,
    ]


def parse_cover_text(
    sample: Sample, stdout: str
) -> tuple[list[Case], list[Diagnostic]]:
    """Parse one candidate per non-empty line, isolating malformed lines."""
    cases: list[Case] = []
    diagnostics: list[Diagnostic] = []
    seen: set[tuple[int, ...]] = set()
    for line_number, original in enumerate(stdout.splitlines(), start=1):
        if not original.strip():
            continue
        try:
            candidate = ast.literal_eval(original)
        except (SyntaxError, ValueError, TypeError) as error:
            diagnostics.append(
                Diagnostic(
                    "cover",
                    "error",
                    f"第 {line_number} 行无法解析：{type(error).__name__}: {error}；"
                    f"原文：{original}",
                )
            )
            continue
        if not isinstance(candidate, dict):
            diagnostics.append(
                Diagnostic(
                    "cover",
                    "error",
                    f"第 {line_number} 行不是参数字典：{type(candidate).__name__}；"
                    f"原文：{original}",
                )
            )
            continue
        if not accepts(sample, candidate):
            diagnostics.append(
                Diagnostic(
                    "cover",
                    "error",
                    f"第 {line_number} 行不在输入域内或参数不合法；原文：{original}",
                )
            )
            continue
        append_unique(sample, cases, seen, candidate, ("cover",))
    return cases, diagnostics


def cover_cases(
    sample: Sample, *, runner: Callable[..., Any] | None = None
) -> ToolCandidates:
    run = run_command(
        cover_command(sample), timeout=PROCESS_TIMEOUT_S, runner=runner
    )
    raw = run.message()
    if run.timed_out:
        return ToolCandidates(diagnostics=[Diagnostic("cover", "timeout", raw)])
    if run.exception or run.returncode != 0:
        return ToolCandidates(diagnostics=[Diagnostic("cover", "error", raw)])
    cases, line_diagnostics = parse_cover_text(sample, run.stdout)
    return ToolCandidates(
        cases=cases,
        diagnostics=[Diagnostic("cover", "ok", raw), *line_diagnostics],
    )
