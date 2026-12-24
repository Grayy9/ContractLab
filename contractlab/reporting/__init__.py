"""运行报告汇总与 Streamlit 展示、导出模块。"""

from contractlab.reporting.experiment import (
    EXPERIMENT_SAMPLES,
    aggregate_experiments,
    build_detection_chart_rows,
    export_experiment_summary,
    render_detection_svg,
)
from contractlab.reporting.export import export_report
from contractlab.reporting.summary import SUMMARY_FIELDS, summarize_report
from contractlab.reporting.view import render_report

__all__ = [
    "EXPERIMENT_SAMPLES",
    "SUMMARY_FIELDS",
    "aggregate_experiments",
    "build_detection_chart_rows",
    "export_experiment_summary",
    "export_report",
    "render_detection_svg",
    "render_report",
    "summarize_report",
]
