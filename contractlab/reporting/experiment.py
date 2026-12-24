"""多轮实验汇总重算、溯源与图表数据导出（仅依赖标准库）。"""

from __future__ import annotations

import csv
import html
import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from contractlab.models import RunReport
from contractlab.reporting.summary import SUMMARY_FIELDS, format_ratio, summarize_report

EXPERIMENT_SAMPLES = ("temperature", "discount", "clamp", "parking", "maximum")

ROUND_FIELDS = (
    "strategy",
    "seed",
    "numerator",
    "denominator",
    "detection_rate",
    "detected_samples",
    "missing_samples",
    "timeout_runs",
    "unknown_runs",
    "tool_failure_runs",
    "run_ids",
)


def _deduplicate_reports(
    reports: Sequence[RunReport],
) -> tuple[list[RunReport], list[str]]:
    seen: set[str] = set()
    unique: list[RunReport] = []
    duplicates: list[str] = []
    for report in reports:
        if report.run_id in seen:
            duplicates.append(report.run_id)
            continue
        seen.add(report.run_id)
        unique.append(report)
    return unique, duplicates


def _diagnostic_statuses(report: RunReport) -> set[str]:
    statuses: set[str] = set()
    if report.generation is not None:
        for diag in report.generation.diagnostics:
            statuses.add(diag.status)
    return statuses


def _has_timeout(report: RunReport) -> bool:
    if "timeout" in _diagnostic_statuses(report):
        return True
    return bool(report.error and "timeout" in report.error.lower())


def _has_unknown(report: RunReport) -> bool:
    return "unknown" in _diagnostic_statuses(report)


def _has_tool_failure(report: RunReport) -> bool:
    if report.failed_stage is not None:
        return True
    return "error" in _diagnostic_statuses(report)


def aggregate_experiments(
    reports: Sequence[RunReport],
    *,
    planned_samples: Sequence[str] = EXPERIMENT_SAMPLES,
) -> dict[str, Any]:
    """从原始 RunReport 列表重算各策略检出率、误报、覆盖与耗时。

    - 按 run_id 去重，并在同一轮次内对 sample_id 去重（同一组重复命中只计一次）。
    - 保留计划分母 len(planned_samples)；超时、无结论和工具故障单独计数。
    - 修正版上出现的 fail/violation 单独记录为待复核的疑似误报。
    """
    unique_reports, duplicate_run_ids = _deduplicate_reports(reports)
    planned = tuple(dict.fromkeys(planned_samples))
    planned_set = set(planned)
    denominator = len(planned)

    by_strategy: dict[str, list[RunReport]] = defaultdict(list)
    excluded_runs: list[str] = []
    for report in unique_reports:
        if report.sample.sample_id in planned_set:
            by_strategy[report.strategy].append(report)
        else:
            excluded_runs.append(report.run_id)

    strategies: dict[str, Any] = {}
    run_summaries: list[dict[str, Any]] = []
    coverage_records: list[dict[str, Any]] = []

    for report in unique_reports:
        summary = summarize_report(report)
        run_summaries.append(summary)
        coverage_records.append(
            {
                "run_id": summary["run_id"],
                "sample_id": summary["sample_id"],
                "variant": summary["variant"],
                "strategy": summary["strategy"],
                "seed": summary["seed"],
                "lines_covered": summary["lines_covered"],
                "lines_total": summary["lines_total"],
                "line_label": format_ratio(
                    summary["lines_covered"],
                    summary["lines_total"],
                    "行",
                    "无可执行语句",
                ),
                "branches_covered": summary["branches_covered"],
                "branches_total": summary["branches_total"],
                "branch_label": format_ratio(
                    summary["branches_covered"],
                    summary["branches_total"],
                    "条",
                    "无分支",
                ),
            }
        )

    for strategy, items in sorted(by_strategy.items()):
        buggy_by_seed: dict[int, list[RunReport]] = defaultdict(list)
        fixed_items: list[RunReport] = []
        output_fail_cases = 0
        contract_violation_cases = 0
        execution_error_cases = 0
        timeout_run_ids: list[str] = []
        unknown_run_ids: list[str] = []
        tool_failure_run_ids: list[str] = []
        gen_times: list[float] = []
        exec_times: list[float] = []

        for report in items:
            if _has_timeout(report):
                timeout_run_ids.append(report.run_id)
            if _has_unknown(report):
                unknown_run_ids.append(report.run_id)
            if _has_tool_failure(report):
                tool_failure_run_ids.append(report.run_id)

            if report.sample.variant == "buggy":
                buggy_by_seed[report.seed].append(report)
                if report.generation is not None:
                    gen_times.append(report.generation.elapsed_s)
            else:
                fixed_items.append(report)

            if report.execution is not None:
                exec_times.append(report.execution.elapsed_s)
                for row in report.execution.results:
                    if row.verdict == "fail":
                        output_fail_cases += 1
                    elif row.verdict == "violation":
                        contract_violation_cases += 1
                    elif row.verdict == "error":
                        execution_error_cases += 1

        rounds: list[dict[str, Any]] = []
        for seed in sorted(buggy_by_seed):
            round_reports = buggy_by_seed[seed]
            present_samples: set[str] = set()
            detected_map: dict[str, list[str]] = defaultdict(list)
            round_timeouts: list[str] = []
            round_unknowns: list[str] = []
            round_tool_failures: list[str] = []
            round_run_ids: list[str] = []

            for report in round_reports:
                sid = report.sample.sample_id
                present_samples.add(sid)
                round_run_ids.append(report.run_id)
                if _has_timeout(report):
                    round_timeouts.append(report.run_id)
                if _has_unknown(report):
                    round_unknowns.append(report.run_id)
                if _has_tool_failure(report):
                    round_tool_failures.append(report.run_id)
                if report.execution is not None and any(
                    row.verdict in ("fail", "violation")
                    for row in report.execution.results
                ):
                    detected_map[sid].append(report.run_id)

            detected_samples = sorted(detected_map)
            numerator = len(detected_samples)
            rate = (numerator / denominator) if denominator > 0 else None
            rounds.append(
                {
                    "strategy": strategy,
                    "seed": seed,
                    "numerator": numerator,
                    "denominator": denominator,
                    "detection_rate": rate,
                    "detected_samples": detected_samples,
                    "detected_run_ids": {k: sorted(v) for k, v in sorted(detected_map.items())},
                    "missing_samples": sorted(planned_set - present_samples),
                    "timeout_runs": sorted(round_timeouts),
                    "unknown_runs": sorted(round_unknowns),
                    "tool_failure_runs": sorted(round_tool_failures),
                    "run_ids": sorted(round_run_ids),
                }
            )

        rates = [r["detection_rate"] for r in rounds if r["detection_rate"] is not None]
        false_positive_runs = sorted(
            report.run_id
            for report in fixed_items
            if report.execution is not None
            and any(row.verdict in ("fail", "violation") for row in report.execution.results)
        )

        strategies[strategy] = {
            "rounds": rounds,
            "mean_detection_rate": (sum(rates) / len(rates)) if rates else None,
            "min_detection_rate": min(rates) if rates else None,
            "max_detection_rate": max(rates) if rates else None,
            "false_positive_runs": false_positive_runs,
            "output_fail_cases": output_fail_cases,
            "contract_violation_cases": contract_violation_cases,
            "execution_error_cases": execution_error_cases,
            "timeout_runs": sorted(timeout_run_ids),
            "unknown_runs": sorted(unknown_run_ids),
            "tool_failure_runs": sorted(tool_failure_run_ids),
            "generation_elapsed_s": {
                "total": sum(gen_times) if gen_times else None,
                "mean": (sum(gen_times) / len(gen_times)) if gen_times else None,
                "count": len(gen_times),
            },
            "execution_elapsed_s": {
                "total": sum(exec_times) if exec_times else None,
                "mean": (sum(exec_times) / len(exec_times)) if exec_times else None,
                "count": len(exec_times),
            },
        }

    return {
        "planned_samples": list(planned),
        "planned_denominator": denominator,
        "duplicate_run_ids": duplicate_run_ids,
        "excluded_run_ids": sorted(excluded_runs),
        "strategies": strategies,
        "runs": run_summaries,
        "coverage": coverage_records,
        "limitations": (
            "本实验基于 5 组小样本纯函数且每轮预算上限为 10 个有效输入，"
            "随机策略受种子影响较大，结果不能直接推广至大型真实工程。"
        ),
    }


def build_detection_chart_rows(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """生成带 run_id 溯源信息的检出率图表行数据。"""
    rows: list[dict[str, Any]] = []
    for strategy in sorted(summary["strategies"]):
        for round_info in summary["strategies"][strategy]["rounds"]:
            rows.append(
                {
                    "strategy": round_info["strategy"],
                    "seed": round_info["seed"],
                    "numerator": round_info["numerator"],
                    "denominator": round_info["denominator"],
                    "detection_rate": round_info["detection_rate"],
                    "detected_samples": round_info["detected_samples"],
                    "detected_run_ids": round_info["detected_run_ids"],
                    "run_ids": round_info["run_ids"],
                }
            )
    return rows


def render_detection_svg(summary: dict[str, Any]) -> str:
    """用纯标准库生成各策略检出率对比 SVG 图，保留 run_id 与分子分母提示。"""
    strategies = sorted(summary["strategies"])
    width = 640
    height = 300
    margin_left = 70
    margin_bottom = 60
    margin_top = 40
    plot_w = width - margin_left - 40
    plot_h = height - margin_top - margin_bottom

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text { font-family: sans-serif; font-size: 12px; fill: #1e293b; }</style>',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{width / 2:.0f}" y="22" text-anchor="middle" font-weight="bold">各策略预置错误检出率（保留计划分母 {summary["planned_denominator"]}）</text>',
        f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{margin_top + plot_h}" stroke="#64748b"/>',
        f'<line x1="{margin_left}" y1="{margin_top + plot_h}" x2="{margin_left + plot_w}" y2="{margin_top + plot_h}" stroke="#64748b"/>',
    ]

    for tick in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        y = margin_top + plot_h * (1 - tick)
        lines.append(
            f'<line x1="{margin_left}" y1="{y:.1f}" x2="{margin_left + plot_w}" y2="{y:.1f}" stroke="#e2e8f0" stroke-dasharray="3,3"/>'
        )
        lines.append(
            f'<text x="{margin_left - 8}" y="{y + 4:.1f}" text-anchor="end">{int(tick * 100)}%</text>'
        )

    if strategies:
        slot = plot_w / len(strategies)
        bar_w = min(80.0, slot * 0.55)
        for index, strategy in enumerate(strategies):
            info = summary["strategies"][strategy]
            mean = info["mean_detection_rate"]
            cx = margin_left + slot * (index + 0.5)
            lines.append(
                f'<text x="{cx:.1f}" y="{margin_top + plot_h + 22}" text-anchor="middle">{html.escape(strategy)}</text>'
            )
            if mean is None:
                lines.append(
                    f'<text x="{cx:.1f}" y="{margin_top + plot_h - 8}" text-anchor="middle" fill="#64748b">无有效轮次</text>'
                )
                continue
            bar_h = plot_h * mean
            y = margin_top + plot_h - bar_h
            run_ids = [rid for r in info["rounds"] for rid in r["run_ids"]]
            round_desc = "; ".join(
                f"seed={r['seed']}: {r['numerator']}/{r['denominator']} ({','.join(r['run_ids'])})"
                for r in info["rounds"]
            )
            tooltip = html.escape(f"{strategy} mean={mean:.2%} | {round_desc}")
            lines.append(
                f'<rect x="{cx - bar_w / 2:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" fill="#234b85" data-run-ids="{html.escape(",".join(run_ids))}"><title>{tooltip}</title></rect>'
            )
            low, high = info["min_detection_rate"], info["max_detection_rate"]
            if low is not None and high is not None and high > low:
                y_low = margin_top + plot_h * (1 - low)
                y_high = margin_top + plot_h * (1 - high)
                lines.append(
                    f'<line x1="{cx:.1f}" y1="{y_high:.1f}" x2="{cx:.1f}" y2="{y_low:.1f}" stroke="#bd5b20" stroke-width="2"/>'
                )
                lines.append(
                    f'<line x1="{cx - 8:.1f}" y1="{y_high:.1f}" x2="{cx + 8:.1f}" y2="{y_high:.1f}" stroke="#bd5b20" stroke-width="2"/>'
                )
                lines.append(
                    f'<line x1="{cx - 8:.1f}" y1="{y_low:.1f}" x2="{cx + 8:.1f}" y2="{y_low:.1f}" stroke="#bd5b20" stroke-width="2"/>'
                )
            lines.append(
                f'<text x="{cx:.1f}" y="{max(margin_top + 12, y - 6):.1f}" text-anchor="middle">{mean:.0%}</text>'
            )

    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def export_experiment_summary(
    reports: Sequence[RunReport],
    output_dir: Path,
    *,
    planned_samples: Sequence[str] = EXPERIMENT_SAMPLES,
) -> dict[str, Any]:
    """导出多轮汇总 JSON、轮次 CSV、单轮明细 CSV 与可溯源 SVG 图表。"""
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    summary = aggregate_experiments(reports, planned_samples=planned_samples)
    chart_rows = build_detection_chart_rows(summary)
    summary["chart_rows"] = chart_rows

    (target_dir / "experiment_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    with (target_dir / "experiment_rounds.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ROUND_FIELDS)
        writer.writeheader()
        for row in chart_rows:
            strategy = row["strategy"]
            seed = row["seed"]
            detail = next(
                r for r in summary["strategies"][strategy]["rounds"] if r["seed"] == seed
            )
            writer.writerow(
                {
                    "strategy": strategy,
                    "seed": seed,
                    "numerator": detail["numerator"],
                    "denominator": detail["denominator"],
                    "detection_rate": "" if detail["detection_rate"] is None else detail["detection_rate"],
                    "detected_samples": ";".join(detail["detected_samples"]),
                    "missing_samples": ";".join(detail["missing_samples"]),
                    "timeout_runs": ";".join(detail["timeout_runs"]),
                    "unknown_runs": ";".join(detail["unknown_runs"]),
                    "tool_failure_runs": ";".join(detail["tool_failure_runs"]),
                    "run_ids": ";".join(detail["run_ids"]),
                }
            )

    with (target_dir / "experiment_runs.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        for run_row in summary["runs"]:
            writer.writerow(
                {
                    field: "" if run_row[field] is None else run_row[field]
                    for field in SUMMARY_FIELDS
                }
            )

    (target_dir / "detection_rate.svg").write_text(
        render_detection_svg(summary),
        encoding="utf-8",
    )
    return summary
