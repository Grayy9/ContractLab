"""Streamlit workspace for inspecting functions and running ContractLab experiments."""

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


def show_source(info: FunctionInfo) -> None:
    st.subheader("函数源码", anchor=False)
    st.caption(f"{info.module.replace('.', '/')}.py　·　第 {info.start_line} 至 {info.end_line} 行")
    lines = info.source.splitlines()
    start = info.end_line - len(lines) + 1
    numbered = "\n".join(f"{i:>3}   {line}" for i, line in enumerate(lines, start))
    st.code(numbered, language="python", wrap_lines=True)
    for contract in info.contracts:
        kind = "前置条件" if contract.kind == "require" else "后置条件"
        st.markdown(f"**{kind}**　`L{contract.line}`　`{contract.expression}`")


def show_analysis(info: FunctionInfo, coverage: Coverage | None = None) -> None:
    source, flow = st.columns([1.1, 1], gap="medium")
    with source:
        show_source(info)
    with flow:
        st.subheader("条件分支", anchor=False)
        for branch in info.branches:
            st.markdown(f"**L{branch.line}**　`{branch.condition}`")
            st.caption(f"真 → {branch.true_line} 行　　假 → {branch.false_line} 行")
        if not info.branches:
            st.caption("该函数没有条件分支。")
        executed = tuple(coverage.executed_branches) if coverage else ()
        missing = tuple(coverage.missing_branches) if coverage else ()
        dot, unknown = dot_source(info, coverage)
        st.graphviz_chart(dot, width="stretch", height=340, alt="函数控制流图及实测分支覆盖")
        if coverage:
            total = len(executed) + len(missing)
            st.caption(f"函数级分支覆盖　{len(executed)}/{total} 条" if total
                       else "函数级分支覆盖　该函数没有可统计的条件分支。")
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
    try:
        info = report.analysis if report else analyze(sample)
        if info:
            coverage = report.execution.coverage if report and report.execution else None
            show_analysis(info, coverage)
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
