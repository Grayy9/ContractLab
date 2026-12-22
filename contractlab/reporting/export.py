"""将单轮 RunReport 导出为 report.json 明细与 summary.csv 汇总。"""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from contractlab.models import RunReport
from contractlab.reporting.summary import SUMMARY_FIELDS, summarize_report


def build_report_payload(report: RunReport) -> dict[str, Any]:
    """构建完整 JSON 载荷，保留部分报告的失败阶段与所有已有字段。"""
    summary = summarize_report(report)
    return {
        "summary": summary,
        "run_id": report.run_id,
        "sample": asdict(report.sample),
        "strategy": report.strategy,
        "seed": report.seed,
        "limit": report.limit,
        "failed_stage": report.failed_stage,
        "error": report.error,
        "analysis": asdict(report.analysis) if report.analysis is not None else None,
        "generation": asdict(report.generation) if report.generation is not None else None,
        "execution": asdict(report.execution) if report.execution is not None else None,
    }


def export_report(report: RunReport, output_dir: Path) -> None:
    """在指定独立目录写入 report.json 与 summary.csv。"""
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    payload = build_report_payload(report)
    (target_dir / "report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    csv_row = {
        field: "" if payload["summary"][field] is None else payload["summary"][field]
        for field in SUMMARY_FIELDS
    }
    with (target_dir / "summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        writer.writerow(csv_row)
