import csv
import json
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from contractlab.models import (
    Case,
    CaseResult,
    Coverage,
    Diagnostic,
    ExecutionResult,
    GenerationResult,
    RunReport,
)
from contractlab.reporting import (
    SUMMARY_FIELDS,
    export_report,
    summarize_report,
)
from samples import catalog


def _fixed_completed_report() -> RunReport:
    sample = catalog()["grade", "buggy"]
    cases = [
        Case("grade", "buggy", {"score": 50}, ("manual",)),
        Case("grade", "buggy", {"score": 60}, ("check", "cover")),
        Case("grade", "buggy", {"score": 80}, ("manual",)),
        Case("grade", "buggy", {"score": 90}, ("random",)),
        Case("grade", "buggy", {"score": 100}, ("cover",)),
    ]
    results = [
        CaseResult(cases[0], False, False, "pass", None, 0.001),
        CaseResult(cases[1], True, None, "violation", "score >= 60 violated", 0.002),
        CaseResult(cases[2], True, True, "pass", None, 0.001),
        CaseResult(cases[3], True, False, "fail", None, 0.001),
        CaseResult(cases[4], True, None, "error", "RuntimeError: boom", 0.003),
    ]
    generation = GenerationResult(
        cases=cases,
        diagnostics=[
            Diagnostic("check", "counterexample", "is_pass(60)"),
            Diagnostic("cover", "timeout", "per_condition_timeout=2s"),
        ],
        elapsed_s=1.25,
    )
    execution = ExecutionResult(
        results=results,
        coverage=Coverage([11, 12, 13], [], [(11, 12), (11, 13)], []),
        elapsed_s=0.35,
    )
    return RunReport(
        run_id="run-fixed-001",
        sample=sample,
        strategy="symbolic",
        seed=0,
        limit=10,
        analysis=None,
        generation=generation,
        execution=execution,
        failed_stage=None,
        error=None,
    )


def _render_with_apptest(report: RunReport) -> AppTest:
    # 将固定报告注入页面脚本，直接验证真实 render_report 输出的指标与表格。
    def script():
        import streamlit as st
        from contractlab.reporting import render_report as _render

        _render(st.session_state["__report__"])

    app = AppTest.from_function(script, default_timeout=15)
    app.session_state["__report__"] = report
    return app.run()


class ReportingTests(unittest.TestCase):
    def test_page_json_and_csv_have_consistent_summary_counts(self):
        report = _fixed_completed_report()
        summary = summarize_report(report)

        with tempfile.TemporaryDirectory() as directory:
            out_dir = Path(directory) / report.run_id
            export_report(report, out_dir)
            json_data = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
            with (out_dir / "summary.csv").open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual(len(rows), 1)
        csv_row = rows[0]
        self.assertEqual(tuple(csv_row.keys()), SUMMARY_FIELDS)
        self.assertEqual(json_data["summary"], summary)

        # 核对 CSV 汇总字段与 JSON 完全一致。
        for field in (
            "run_id",
            "sample_id",
            "variant",
            "strategy",
            "seed",
            "limit",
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
        ):
            self.assertEqual(csv_row[field], str(summary[field]))
        self.assertAlmostEqual(float(csv_row["generation_elapsed_s"]), 1.25)
        self.assertAlmostEqual(float(csv_row["execution_elapsed_s"]), 0.35)
        self.assertAlmostEqual(float(csv_row["total_elapsed_s"]), 1.60)
        self.assertEqual(csv_row["failed_stage"], "")

        # 核对 JSON 保留逐例参数、来源、异常与原始诊断。
        self.assertEqual(len(json_data["execution"]["results"]), 5)
        self.assertEqual(json_data["execution"]["results"][1]["case"]["args"], {"score": 60})
        self.assertEqual(
            json_data["execution"]["results"][1]["case"]["sources"], ["check", "cover"]
        )
        self.assertEqual(
            json_data["execution"]["results"][1]["error"], "score >= 60 violated"
        )
        self.assertEqual(len(json_data["generation"]["diagnostics"]), 2)
        self.assertEqual(
            json_data["generation"]["diagnostics"][0],
            {"tool": "check", "status": "counterexample", "message": "is_pass(60)"},
        )

        # 核对 Streamlit 页面展示的数字与 JSON / CSV 一致。
        app = _render_with_apptest(report)
        self.assertFalse(app.exception)
        metrics = {m.label: m.value for m in app.metric}
        self.assertEqual(metrics["实际例数"], str(summary["actual_cases"]))
        self.assertEqual(metrics["通过"], str(summary["pass_count"]))
        self.assertEqual(metrics["失败"], str(summary["fail_count"]))
        self.assertEqual(metrics["违反契约"], str(summary["violation_count"]))
        self.assertEqual(metrics["执行错误"], str(summary["error_count"]))
        self.assertEqual(metrics["语句覆盖"], "3/3 行")
        self.assertEqual(metrics["分支覆盖"], "2/2 条")
        self.assertEqual(metrics["生成用时 (s)"], "1.2500")
        self.assertEqual(metrics["回放用时 (s)"], "0.3500")
        self.assertEqual(len(app.dataframe), 2)

    def test_partial_report_preserves_failed_stage_and_existing_fields(self):
        sample = catalog()["grade", "buggy"]
        generated = GenerationResult(
            cases=[Case("grade", "buggy", {"score": 60}, ("check",))],
            diagnostics=[Diagnostic("check", "counterexample", "is_pass(60)")],
            elapsed_s=0.8,
        )
        partial = RunReport(
            run_id="run-partial-002",
            sample=sample,
            strategy="symbolic",
            seed=0,
            limit=10,
            analysis=None,
            generation=generated,
            execution=None,
            failed_stage="execution",
            error="RuntimeError: replay crashed",
        )
        with tempfile.TemporaryDirectory() as directory:
            out_dir = Path(directory) / partial.run_id
            export_report(partial, out_dir)
            json_data = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
            with (out_dir / "summary.csv").open(encoding="utf-8", newline="") as handle:
                row = next(csv.DictReader(handle))

        self.assertEqual(json_data["failed_stage"], "execution")
        self.assertEqual(json_data["error"], "RuntimeError: replay crashed")
        self.assertEqual(json_data["generation"]["cases"][0]["args"], {"score": 60})
        self.assertEqual(json_data["generation"]["diagnostics"][0]["tool"], "check")
        self.assertIsNone(json_data["execution"])
        self.assertIsNone(json_data["summary"]["actual_cases"])
        self.assertIsNone(json_data["summary"]["pass_count"])
        self.assertIsNone(json_data["summary"]["branches_total"])

        self.assertEqual(row["failed_stage"], "execution")
        self.assertEqual(row["error"], "RuntimeError: replay crashed")
        self.assertEqual(row["generated_cases"], "1")
        self.assertEqual(row["actual_cases"], "")
        self.assertEqual(row["pass_count"], "")
        self.assertEqual(row["branches_total"], "")
        self.assertAlmostEqual(float(row["generation_elapsed_s"]), 0.8)
        self.assertEqual(row["execution_elapsed_s"], "")

    def test_zero_denominator_coverage_displays_explicit_labels(self):
        report = _fixed_completed_report()
        report.execution = ExecutionResult(
            results=[],
            coverage=Coverage([], [], [], []),
            elapsed_s=0.01,
        )
        app = _render_with_apptest(report)
        self.assertFalse(app.exception)
        metrics = {m.label: m.value for m in app.metric}
        self.assertEqual(metrics["实际例数"], "0")
        self.assertEqual(metrics["语句覆盖"], "无可执行语句")
        self.assertEqual(metrics["分支覆盖"], "无分支")


if __name__ == "__main__":
    unittest.main()
