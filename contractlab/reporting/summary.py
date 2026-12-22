"""从 RunReport 生成统一汇总字典，供页面与导出文件共用。"""

from __future__ import annotations

from collections import Counter
from typing import Any

from contractlab.models import RunReport

VERDICTS = ("pass", "fail", "violation", "error")

SUMMARY_FIELDS = (
    "run_id",
    "sample_id",
    "variant",
    "strategy",
    "seed",
    "limit",
    "failed_stage",
    "error",
    "generated_cases",
    "actual_cases",
    "pass_count",
    "fail_count",
    "violation_count",
    "error_count",
    "lines_covered",
    "lines_total",
    "branches_covered",
    "branches_total",
    "generation_elapsed_s",
    "execution_elapsed_s",
    "total_elapsed_s",
)


def summarize_report(report: RunReport) -> dict[str, Any]:
    """提取单轮运行的汇总统计；未完成阶段保留 None 以便区分未执行与零计数。"""
    generation = report.generation
    execution = report.execution

    generated_cases = len(generation.cases) if generation is not None else None
    generation_elapsed_s = generation.elapsed_s if generation is not None else None

    if execution is not None:
        counts = Counter(row.verdict for row in execution.results)
        actual_cases: int | None = len(execution.results)
        pass_count: int | None = counts["pass"]
        fail_count: int | None = counts["fail"]
        violation_count: int | None = counts["violation"]
        error_count: int | None = counts["error"]
        execution_elapsed_s: float | None = execution.elapsed_s
        cov = execution.coverage
    else:
        actual_cases = None
        pass_count = None
        fail_count = None
        violation_count = None
        error_count = None
        execution_elapsed_s = None
        cov = None

    if cov is not None:
        lines_covered: int | None = len(cov.executed_lines)
        lines_total: int | None = lines_covered + len(cov.missing_lines)
        branches_covered: int | None = len(cov.executed_branches)
        branches_total: int | None = branches_covered + len(cov.missing_branches)
    else:
        lines_covered = None
        lines_total = None
        branches_covered = None
        branches_total = None

    if generation_elapsed_s is not None or execution_elapsed_s is not None:
        total_elapsed_s: float | None = (generation_elapsed_s or 0.0) + (
            execution_elapsed_s or 0.0
        )
    else:
        total_elapsed_s = None

    return {
        "run_id": report.run_id,
        "sample_id": report.sample.sample_id,
        "variant": report.sample.variant,
        "strategy": report.strategy,
        "seed": report.seed,
        "limit": report.limit,
        "failed_stage": report.failed_stage,
        "error": report.error,
        "generated_cases": generated_cases,
        "actual_cases": actual_cases,
        "pass_count": pass_count,
        "fail_count": fail_count,
        "violation_count": violation_count,
        "error_count": error_count,
        "lines_covered": lines_covered,
        "lines_total": lines_total,
        "branches_covered": branches_covered,
        "branches_total": branches_total,
        "generation_elapsed_s": generation_elapsed_s,
        "execution_elapsed_s": execution_elapsed_s,
        "total_elapsed_s": total_elapsed_s,
    }


def format_ratio(covered: int | None, total: int | None, unit: str, zero_label: str) -> str:
    """将覆盖分子分母格式化为与页面、导出一致的文本。"""
    if covered is None or total is None:
        return "未采集"
    if total == 0:
        return zero_label
    return f"{covered}/{total} {unit}"
