"""Coordinate source analysis, input generation and case replay for a sample."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from importlib import import_module
from typing import get_args
from uuid import uuid4

from contractlab.analysis import analyze
from contractlab.models import Case, GenerationResult, RunReport, Sample, Strategy, Variant

STRATEGIES = get_args(Strategy.__value__)


def run_pair(
    buggy: Sample, fixed: Sample, strategy: Strategy, seed: int, limit: int
) -> tuple[RunReport, RunReport]:
    """Generate once on the buggy version and replay the same inputs on both."""
    if (buggy.variant, fixed.variant) != ("buggy", "fixed") or buggy.sample_id != fixed.sample_id:
        raise ValueError("配对需要同一样本的错误版与修正版")
    if buggy.domain != fixed.domain or buggy.oracle != fixed.oracle:
        raise ValueError("配对样本的输入域与参考规则必须相同")
    first = run_sample(buggy, strategy, seed, limit)
    second = _run(fixed, strategy, seed, limit, reuse=first)
    return first, second


def run_sample(sample: Sample, strategy: Strategy, seed: int, limit: int) -> RunReport:
    """Run one independent experiment, retaining the output of each completed stage."""
    if strategy not in STRATEGIES:
        raise ValueError(f"未知策略 {strategy}")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed 必须为非负整数")
    if type(limit) is not int or limit < 1:
        raise ValueError("limit 必须为正整数")
    return _run(sample, strategy, seed, limit)


def _copy_cases(cases: list[Case], variant: Variant | None = None) -> list[Case]:
    return [replace(case, variant=variant or case.variant, args=case.args.copy()) for case in cases]


def _run(
    sample: Sample, strategy: Strategy, seed: int, limit: int, *, reuse: RunReport | None = None
) -> RunReport:

    report = RunReport(
        run_id=f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{uuid4().hex[:12]}",
        sample=sample,
        strategy=strategy,
        seed=seed,
        limit=limit,
    )

    stage = "analysis"
    try:
        report.analysis = analyze(sample)
        stage = "generation"
        if reuse is None:
            generator = import_module("contractlab.generation")
            report.generation = generator.generate(sample, strategy, seed, limit)
        elif reuse.generation is not None:
            # Only the original run owns the tool diagnostics and generation time.
            report.generation = GenerationResult(_copy_cases(reuse.generation.cases, sample.variant))
        if report.generation is None or not report.generation.cases:
            if reuse is not None:
                raise ValueError(f"配对运行 {reuse.run_id} 未生成可复用的输入")
            diagnostics = report.generation.diagnostics if report.generation is not None else []
            statuses = dict.fromkeys(f"{d.tool}={d.status}" for d in diagnostics)
            detail = f"（{'、'.join(statuses)}）" if statuses else ""
            raise ValueError(f"未生成有效用例{detail}，已跳过回放")

        stage = "execution"
        runner = import_module("contractlab.execution")
        result = runner.replay(sample, _copy_cases(report.generation.cases))
        if [row.case for row in result.results] != report.generation.cases:
            raise ValueError("回放结果与生成用例的数量、内容或顺序不一致")
        report.execution = result
    except Exception as error:
        report.failed_stage = stage
        report.error = describe_error(error)
    return report


def describe_error(error: Exception) -> str:
    if isinstance(error, ModuleNotFoundError) and error.name in {
        "contractlab.generation", "contractlab.execution", "contractlab.reporting"
    }:
        return f"当前版本缺少 {error.name} 模块，请在对应分支合入后重试。"
    message = str(error).strip()
    return f"{type(error).__name__}: {message}" if message else type(error).__name__
