"""在 Streamlit 页面中展示单轮运行的汇总指标、逐例结果与工具诊断。"""

from __future__ import annotations

import streamlit as st

from contractlab.models import RunReport
from contractlab.reporting.summary import format_ratio, summarize_report

_VERDICT_LABELS = {
    "pass": "通过",
    "fail": "失败",
    "violation": "违反契约",
    "error": "执行错误",
}


def render_report(report: RunReport) -> None:
    """渲染已执行完成的单轮运行报告；与 export_report 共用 summarize_report。"""
    summary = summarize_report(report)

    row1 = st.columns(5)
    row1[0].metric("实际例数", summary["actual_cases"] if summary["actual_cases"] is not None else "-")
    row1[1].metric("通过", summary["pass_count"] if summary["pass_count"] is not None else "-")
    row1[2].metric("失败", summary["fail_count"] if summary["fail_count"] is not None else "-")
    row1[3].metric("违反契约", summary["violation_count"] if summary["violation_count"] is not None else "-")
    row1[4].metric("执行错误", summary["error_count"] if summary["error_count"] is not None else "-")

    line_label = format_ratio(
        summary["lines_covered"], summary["lines_total"], "行", "无可执行语句"
    )
    branch_label = format_ratio(
        summary["branches_covered"], summary["branches_total"], "条", "无分支"
    )
    row2 = st.columns(4)
    row2[0].metric("语句覆盖", line_label)
    row2[1].metric("分支覆盖", branch_label)
    gen_s = summary["generation_elapsed_s"]
    exec_s = summary["execution_elapsed_s"]
    row2[2].metric("生成用时 (s)", f"{gen_s:.4f}" if gen_s is not None else "-")
    row2[3].metric("回放用时 (s)", f"{exec_s:.4f}" if exec_s is not None else "-")

    st.caption(
        f"run_id `{summary['run_id']}` · 样本 `{summary['sample_id']}/{summary['variant']}`"
        f" · 策略 `{summary['strategy']}` · 种子 `{summary['seed']}` · 预算 `{summary['limit']}`"
    )

    if report.execution is not None:
        st.markdown("**逐例回放结果**")
        rows = [
            {
                "序号": index,
                "参数": ", ".join(f"{k}={v}" for k, v in item.case.args.items()),
                "来源": ", ".join(item.case.sources),
                "期望": str(item.expected),
                "实际": "-" if item.actual is None else str(item.actual),
                "判定": _VERDICT_LABELS[item.verdict],
                "异常": item.error or "",
                "用时(s)": round(item.elapsed_s, 6),
            }
            for index, item in enumerate(report.execution.results, start=1)
        ]
        st.dataframe(rows, width="stretch", hide_index=True)

    if report.generation is not None and report.generation.diagnostics:
        st.markdown("**工具诊断**")
        diag_rows = [
            {"工具": diag.tool, "状态": diag.status, "说明": diag.message}
            for diag in report.generation.diagnostics
        ]
        st.dataframe(diag_rows, width="stretch", hide_index=True)
