import csv
import json
import tempfile
import unittest
from pathlib import Path

from contractlab.models import (
    Case,
    CaseResult,
    Coverage,
    Diagnostic,
    ExecutionResult,
    GenerationResult,
    RunReport,
    Sample,
)
from contractlab.reporting import (
    EXPERIMENT_SAMPLES,
    aggregate_experiments,
    build_detection_chart_rows,
    export_experiment_summary,
    render_detection_svg,
)


def _dummy_sample(sample_id: str, variant: str = "buggy") -> Sample:
    return Sample(
        sample_id=sample_id,
        title=sample_id,
        variant=variant,
        target=f"samples.{sample_id}.fn",
        oracle=f"samples.{sample_id}.expected",
        domain={"x": (0, 10)},
        manual_cases=({"x": 0},),
    )


def _make_report(
    run_id: str,
    sample_id: str,
    strategy: str,
    seed: int,
    *,
    variant: str = "buggy",
    verdicts: tuple[str, ...] = ("pass",),
    diagnostics: tuple[Diagnostic, ...] = (),
    coverage: Coverage | None = Coverage([1, 2], [], [(1, 2)], [(1, 3)]),
    gen_elapsed: float = 0.5,
    exec_elapsed: float = 0.1,
    failed_stage: str | None = None,
    error: str | None = None,
    with_generation: bool = True,
    with_execution: bool = True,
) -> RunReport:
    sample = _dummy_sample(sample_id, variant)
    cases = [Case(sample_id, variant, {"x": i}, ("random",)) for i in range(len(verdicts))]
    generation = (
        GenerationResult(cases, list(diagnostics), elapsed_s=gen_elapsed)
        if with_generation
        else None
    )
    results = [
        CaseResult(
            case=case,
            expected=1,
            actual=None if verdict in ("violation", "error") else 1,
            verdict=verdict,
            error="err" if verdict in ("violation", "error") else None,
            elapsed_s=exec_elapsed / max(1, len(verdicts)),
        )
        for case, verdict in zip(cases, verdicts, strict=True)
    ]
    execution = (
        ExecutionResult(results, coverage, elapsed_s=exec_elapsed)
        if with_execution
        else None
    )
    return RunReport(
        run_id=run_id,
        sample=sample,
        strategy=strategy,
        seed=seed,
        limit=10,
        generation=generation,
        execution=execution,
        failed_stage=failed_stage,
        error=error,
    )


class ExperimentSummaryTests(unittest.TestCase):
    def test_cross_seed_mean_range_and_traceability(self):
        reports = []
        # random 策略 10 轮：seed 0..9 分别命中 0..4? 按规律设置 2、3、4、5 组便于精确断言。
        hits_per_seed = [2, 3, 2, 4, 5, 3, 2, 4, 3, 2]
        for seed, hit_count in enumerate(hits_per_seed):
            for idx, sid in enumerate(EXPERIMENT_SAMPLES):
                verdict = ("violation",) if idx < hit_count else ("pass",)
                reports.append(
                    _make_report(
                        f"rand-{seed}-{sid}",
                        sid,
                        "random",
                        seed,
                        verdicts=verdict,
                        gen_elapsed=0.2,
                        exec_elapsed=0.05,
                    )
                )
        # 配对的 fixed 轮次不应影响 buggy 的生成耗时均值。
        reports.append(
            _make_report(
                "rand-0-parking-fixed",
                "parking",
                "random",
                0,
                variant="fixed",
                verdicts=("pass",),
                gen_elapsed=0.0,
                exec_elapsed=0.05,
            )
        )

        summary = aggregate_experiments(reports)
        rand = summary["strategies"]["random"]
        self.assertEqual(summary["planned_denominator"], 5)
        self.assertEqual(len(rand["rounds"]), 10)
        self.assertAlmostEqual(rand["mean_detection_rate"], sum(hits_per_seed) / 50)
        self.assertAlmostEqual(rand["min_detection_rate"], 2 / 5)
        self.assertAlmostEqual(rand["max_detection_rate"], 5 / 5)
        self.assertEqual(rand["generation_elapsed_s"]["count"], 50)
        self.assertAlmostEqual(rand["generation_elapsed_s"]["mean"], 0.2)
        self.assertEqual(rand["execution_elapsed_s"]["count"], 51)
        self.assertEqual(rand["false_positive_runs"], [])

        chart_rows = build_detection_chart_rows(summary)
        seed4 = next(r for r in chart_rows if r["seed"] == 4)
        self.assertEqual((seed4["numerator"], seed4["denominator"]), (5, 5))
        self.assertEqual(
            seed4["detected_run_ids"]["parking"], ["rand-4-parking"]
        )

        svg = render_detection_svg(summary)
        self.assertIn("<svg", svg)
        self.assertIn("rand-4-parking", svg)
        self.assertIn("60%", svg)

    def test_duplicate_run_ids_duplicate_sample_hits_and_demo_exclusion(self):
        hit1 = _make_report("dup-1", "parking", "symbolic", 0, verdicts=("violation", "violation"))
        hit1_copy = _make_report("dup-1", "parking", "symbolic", 0, verdicts=("violation",))
        hit2 = _make_report("dup-2", "parking", "symbolic", 0, verdicts=("fail",))
        demo_grade = _make_report("grade-demo", "grade", "symbolic", 0, verdicts=("violation",))

        summary = aggregate_experiments([hit1, hit1_copy, hit2, demo_grade])
        self.assertEqual(summary["duplicate_run_ids"], ["dup-1"])
        self.assertEqual(summary["excluded_run_ids"], ["grade-demo"])

        sym = summary["strategies"]["symbolic"]
        round0 = sym["rounds"][0]
        # 同一组 parking 即使出现多次命中与多个 run_id，分子只计 1，分母仍为 5。
        self.assertEqual(round0["numerator"], 1)
        self.assertEqual(round0["denominator"], 5)
        self.assertAlmostEqual(round0["detection_rate"], 0.2)
        self.assertEqual(round0["detected_run_ids"]["parking"], ["dup-1", "dup-2"])
        self.assertEqual(len(round0["missing_samples"]), 4)
        self.assertEqual(sym["contract_violation_cases"], 2)
        self.assertEqual(sym["output_fail_cases"], 1)

    def test_null_empty_timeout_unknown_tool_failure_and_false_positive(self):
        empty = aggregate_experiments([])
        self.assertEqual(empty["strategies"], {})
        self.assertEqual(empty["planned_denominator"], 5)
        self.assertIn("<svg", render_detection_svg(empty))

        reports = [
            _make_report(
                "sym-timeout",
                "discount",
                "symbolic",
                0,
                diagnostics=(Diagnostic("check", "timeout", "deadline exceeded"),),
                with_execution=False,
                failed_stage="execution",
                error="TimeoutError: deadline exceeded",
            ),
            _make_report(
                "sym-unknown",
                "clamp",
                "symbolic",
                0,
                diagnostics=(Diagnostic("check", "unknown", "solver inconclusive"),),
                verdicts=("error",),
            ),
            _make_report(
                "sym-null",
                "temperature",
                "symbolic",
                0,
                with_generation=False,
                with_execution=False,
                failed_stage="analysis",
                error="SyntaxError: bad source",
            ),
            _make_report(
                "sym-zero-cov",
                "maximum",
                "symbolic",
                0,
                coverage=Coverage([], [], [], []),
                verdicts=("pass",),
            ),
            _make_report(
                "sym-fixed-fp",
                "parking",
                "symbolic",
                0,
                variant="fixed",
                verdicts=("violation",),
            ),
        ]

        summary = aggregate_experiments(reports)
        sym = summary["strategies"]["symbolic"]
        self.assertEqual(sym["rounds"][0]["numerator"], 0)
        self.assertEqual(sym["rounds"][0]["denominator"], 5)
        self.assertEqual(sym["timeout_runs"], ["sym-timeout"])
        self.assertEqual(sym["unknown_runs"], ["sym-unknown"])
        self.assertEqual(sym["tool_failure_runs"], ["sym-null", "sym-timeout"])
        self.assertEqual(sym["execution_error_cases"], 1)
        self.assertEqual(sym["false_positive_runs"], ["sym-fixed-fp"])

        zero_cov = next(c for c in summary["coverage"] if c["run_id"] == "sym-zero-cov")
        self.assertEqual(zero_cov["line_label"], "无可执行语句")
        self.assertEqual(zero_cov["branch_label"], "无分支")

        null_run = next(r for r in summary["runs"] if r["run_id"] == "sym-null")
        self.assertIsNone(null_run["generation_elapsed_s"])
        self.assertIsNone(null_run["execution_elapsed_s"])
        self.assertEqual(null_run["failed_stage"], "analysis")

    def test_export_experiment_summary_writes_consistent_files(self):
        reports = [
            _make_report("m-temp", "temperature", "manual", 0, verdicts=("violation",)),
            _make_report("m-park", "parking", "manual", 0, verdicts=("pass",)),
        ]
        with tempfile.TemporaryDirectory() as directory:
            out_dir = Path(directory) / "exp"
            summary = export_experiment_summary(reports, out_dir)
            json_data = json.loads((out_dir / "experiment_summary.json").read_text(encoding="utf-8"))
            with (out_dir / "experiment_rounds.csv").open(encoding="utf-8", newline="") as handle:
                round_rows = list(csv.DictReader(handle))
            with (out_dir / "experiment_runs.csv").open(encoding="utf-8", newline="") as handle:
                run_rows = list(csv.DictReader(handle))
            svg_text = (out_dir / "detection_rate.svg").read_text(encoding="utf-8")

        self.assertEqual(json_data["planned_denominator"], summary["planned_denominator"])
        self.assertEqual(len(round_rows), 1)
        self.assertEqual(round_rows[0]["numerator"], "1")
        self.assertEqual(round_rows[0]["denominator"], "5")
        self.assertIn("m-temp", round_rows[0]["run_ids"])
        self.assertEqual(len(run_rows), 2)
        self.assertIn("m-temp", svg_text)
        self.assertIn("m-park", svg_text)


if __name__ == "__main__":
    unittest.main()
