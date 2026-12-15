"""Streamlit workspace for inspecting functions and running ContractLab experiments."""

import hashlib
import json
from importlib import import_module
from pathlib import Path

import streamlit as st

from contractlab.analysis import SourceAnalysisError, analyze, dot_source
from contractlab.batch import save_batch
from contractlab.models import Coverage, FunctionInfo, RunReport, Sample
from contractlab.pipeline import STRATEGIES, describe_error, run_pair, run_sample
from samples import catalog


VERSIONS = {"buggy": "错误版", "fixed": "修正版"}
METHODS = {"manual": "人工选例", "random": "随机选例", "symbolic": "符号执行"}
STAGES = {"analysis": "源码分析", "generation": "用例生成", "execution": "用例回放", "reporting": "报告导出"}
GRADE_PREVIEW = Path(__file__).resolve().parent / "tests" / "fixtures" / "grade_preview.json"


def show_source(info: FunctionInfo) -> None:
    st.subheader("函数源码", anchor=False)
    lines = info.source.splitlines()
    start = info.end_line - len(lines) + 1
    st.caption(f"{info.module.replace('.', '/')}.py　·　第 {start} 至 {info.end_line} 行")
    numbered = "\n".join(f"{i:>3}   {line}" for i, line in enumerate(lines, start))
    st.code(numbered, language="python", wrap_lines=True)
    for contract in info.contracts:
        kind = "前置条件" if contract.kind == "require" else "后置条件"
        st.markdown(f"**{kind}**　`L{contract.line}`　`{contract.expression}`")


def grade_preview(info: FunctionInfo, variant: str) -> Coverage | None:
    """Read the cumulative grade example independently of the live pipeline."""
    try:
        snapshot = json.loads(GRADE_PREVIEW.read_text(encoding="utf-8"))[variant]
        digest = hashlib.sha256(info.source.encode("utf-8")).hexdigest()
        if snapshot["source_sha256"] != digest or snapshot["start_line"] != info.start_line:
            st.warning("成绩源码或行号已变更，请重新采集演示快照。")
            return None
        steps = snapshot["steps"]
        scores = [str(step["score"]) for step in steps]
        labels = ["静态图"] + ["、".join(scores[:i]) for i in range(1, len(scores) + 1)]
        count = st.segmented_control(
            "成绩演示 · 固定实测快照（累计输入）", range(len(labels)), format_func=labels.__getitem__,
            default=0, required=True, key="preview", width="stretch",
        )
        if not count:
            return None
        current = steps[count - 1]
        data = current["coverage"]
        coverage = Coverage(
            data["executed_lines"], data["missing_lines"],
            [(start, end) for start, end in data["executed_branches"]],
            [(start, end) for start, end in data["missing_branches"]],
        )
        score, expected = current["score"], current["expected"]
        if current["verdict"] == "violation":
            st.warning(f"**{score} 分违反后置条件**　期望 `{expected}`，契约拦截了返回值。")
        elif current["verdict"] == "pass":
            passed = sum(step["verdict"] == "pass" for step in steps[:count])
            st.success(f"**{score} 分通过**　返回 `{current['actual']}`，累计通过 {passed}/{count} 例。")
        else:
            st.error(f"**{score} 分未通过**　期望 `{expected}`，实际返回 `{current['actual']}`。")
        return coverage
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        st.warning(f"读取成绩演示快照失败。{describe_error(error)}")
        return None


def show_analysis(
    info: FunctionInfo, coverage: Coverage | None = None, *, preview_variant: str | None = None
) -> None:
    source, flow = st.columns([1.6, 1], gap="medium")
    with source:
        show_source(info)
        if preview_variant:
            coverage = grade_preview(info, preview_variant)
    with flow:
        st.subheader("控制流图", anchor=False)
        if coverage:
            lines = len(coverage.executed_lines)
            line_total = lines + len(coverage.missing_lines)
            line_count = f"{lines}/{line_total} 行" if line_total else "无可统计语句"
            branches = len(coverage.executed_branches)
            total = branches + len(coverage.missing_branches)
            branch_count = f"{branches}/{total} 条" if total else "无可统计分支"
            st.caption(f"语句覆盖　{line_count}　·　分支覆盖　{branch_count}")
        else:
            st.caption(f"{len(info.branches)} 个条件判断　·　L 表示源文件行号")
        dot, unknown = dot_source(info, coverage)
        st.graphviz_chart(dot, width="stretch", height=360, alt="函数控制流图及实测分支覆盖")
        if coverage and info.branches:
            st.caption("绿色实线表示已覆盖，橙色虚线表示未覆盖。")
        if unknown:
            st.caption(f"无法映射到静态图的原始覆盖分支　{unknown}")


def show_run(report: RunReport, group: tuple[RunReport, ...]) -> None:
    st.divider()
    title, export = st.columns([3, 1], vertical_alignment="center")
    title.subheader("运行记录", anchor=False)
    title.caption(f"{VERSIONS[report.sample.variant]}　·　{METHODS[report.strategy]}　·　{report.run_id}")
    label = "导出两版记录" if len(group) == 2 else "导出记录"
    if export.button(label, icon=":material/download:", key="export", width="stretch"):
        try:
            path, entries = save_batch([group], Path("runs"))
            for entry in entries:
                if entry.get("export_error"):
                    st.warning(f"{VERSIONS[entry['variant']]}导出失败，已保留快照。{entry['export_error']}")
            st.caption(f"批次清单 `{path}`")
        except OSError as error:
            st.error(f"写入失败。{describe_error(error)}")
    if report.failed_stage:
        st.error(f"{STAGES[report.failed_stage]}失败。{report.error}")
        if report.generation:
            for diagnostic in report.generation.diagnostics:
                st.text(diagnostic.message)
    elif report.execution is not None:
        try:
            import_module("contractlab.reporting").render_report(report)
        except Exception as error:
            st.error(f"报告显示失败。{describe_error(error)}")


def workspace(samples: dict[tuple[str, str], Sample]) -> None:
    titles = {sample.sample_id: sample.title for sample in samples.values()}
    sample_ids = sorted(titles, key=lambda name: name != "grade")
    with st.sidebar:
        st.header("ContractLab", anchor=False)
        sample_id = st.selectbox("测试样本", sample_ids, format_func=titles.get, key="sample")
        strategy = st.radio("输入策略", STRATEGIES, format_func=METHODS.get, key="strategy")
        seed = st.number_input("随机种子", min_value=0, value=0, disabled=strategy != "random", key="seed")
        limit = st.number_input("用例上限", min_value=1, value=10, key="limit")
        run = st.button("运行当前版本", icon=":material/play_arrow:", type="primary", width="stretch", key="run")
        pair = st.button("配对运行", icon=":material/compare_arrows:", width="stretch", key="pair",
                         help="在错误版上生成一次用例，再用同一批输入回放两个版本。")

    title, switch = st.columns([2.2, 1], vertical_alignment="center")
    title.title(titles[sample_id], anchor=False)
    variant = switch.segmented_control(
        "函数版本", list(VERSIONS), default="buggy", required=True, format_func=VERSIONS.get,
        key="variant", label_visibility="collapsed", width="stretch",
    )
    sample = samples.get((sample_id, variant))
    if sample is None:
        st.warning(f"该样本还未登记{VERSIONS[variant]}。")
        return
    domain = "，".join(f"{key} ∈ [{low}, {high}]" for key, (low, high) in sample.domain.items())
    title.caption(f"{sample.target}　·　{domain}")

    seed = seed if strategy == "random" else 0
    settings = (sample_id, strategy, seed, limit)
    records = st.session_state.setdefault("records", {})
    if run or pair:
        try:
            if pair:
                group = run_pair(samples[sample_id, "buggy"], samples[sample_id, "fixed"], strategy, seed, limit)
            else:
                group = (run_sample(sample, strategy, seed, limit),)
                # A single run supersedes the pair on both sides of the version switch.
                previous = records.get((settings, variant), ())
                if len(previous) == 2:
                    for result in previous:
                        del records[settings, result.sample.variant]
            for result in group:
                records[settings, result.sample.variant] = group
        except (KeyError, ValueError) as error:
            st.error(f"无法启动本次运行。{describe_error(error)}")
            return
    group = records.get((settings, variant), ())
    report = next((r for r in group if r.sample.variant == variant), None)
    if report and sample_id == "grade":
        if not st.sidebar.toggle("显示本次运行记录", value=True, key=f"result-{group[0].run_id}",
                                 help="关闭后可查看成绩演示的固定实测快照。"):
            report = None
    try:
        info = report.analysis if report else analyze(sample)
        if info:
            coverage = report.execution.coverage if report and report.execution else None
            preview = variant if sample_id == "grade" and not report else None
            show_analysis(info, coverage, preview_variant=preview)
    except SourceAnalysisError as error:
        st.error(str(error))
    if report:
        show_run(report, group)


def main() -> None:
    st.set_page_config(page_title="ContractLab · 契约实验", page_icon=":material/experiment:", layout="wide")

    def skipped(module: str, error: Exception) -> None:
        st.sidebar.warning(f"已跳过 {module}。{describe_error(error)}")

    samples = catalog(on_error=skipped)
    if samples:
        workspace(samples)
    else:
        st.info("请在 samples 目录登记测试样本。")


if __name__ == "__main__":
    main()
