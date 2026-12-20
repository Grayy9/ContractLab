import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from contractlab.execution import replay
from contractlab.models import Case, GenerationResult, Sample
from contractlab.pipeline import run_sample
from samples import catalog


FIXTURE = Path(__file__).parents[1] / "fixtures" / "grade.json"
NOT_CALLABLE = 123


def _target_with_type_and_value_mismatch(score: int) -> int | bool:
    if score == 50:
        return 0  # int 0 != bool False
    if score == 60:
        return 1  # int 1 != bool True
    if score == 80:
        return False  # wrong value
    return score >= 60


def _target_raises_runtime_error(score: int) -> bool:
    if score == 60:
        raise ZeroDivisionError("division by zero at boundary")
    return score >= 60


def _oracle_raises(score: int) -> bool:
    raise ValueError(f"oracle crashed on {score}")


def _oracle_bad_type(score: int) -> str:
    return "yes" if score >= 60 else "no"


def _load_grade_cases() -> list[Case]:
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return [Case(**{**row, "sources": tuple(row["sources"])}) for row in rows]


class ReplayTests(unittest.TestCase):
    def setUp(self):
        samples = catalog()
        self.buggy = samples["grade", "buggy"]
        self.fixed = samples["grade", "fixed"]
        self.cases = _load_grade_cases()

    def test_grade_buggy_preserves_order_and_continues_after_violation(self):
        ordered = [self.cases[0], self.cases[2], self.cases[1]]
        run = replay(self.buggy, ordered)
        self.assertEqual([r.verdict for r in run.results], ["pass", "violation", "pass"])
        self.assertEqual([r.case for r in run.results], ordered)
        self.assertEqual([r.expected for r in run.results], [False, True, True])
        self.assertEqual([r.actual for r in run.results], [False, None, True])
        self.assertIsNone(run.results[0].error)
        self.assertIsNotNone(run.results[1].error)
        self.assertIn("score >= 60", run.results[1].error)
        self.assertIsNone(run.results[2].error)
        self.assertIsNotNone(run.coverage)
        self.assertGreaterEqual(run.elapsed_s, 0.0)
        self.assertTrue(all(r.elapsed_s >= 0.0 for r in run.results))

    def test_grade_fixed_passes_all_cases_with_updated_variant(self):
        ordered = [replace(c, variant="fixed") for c in (self.cases[0], self.cases[2], self.cases[1])]
        run = replay(self.fixed, ordered)
        self.assertEqual([r.verdict for r in run.results], ["pass", "pass", "pass"])
        self.assertEqual([r.actual for r in run.results], [False, True, True])
        self.assertEqual([r.error for r in run.results], [None, None, None])

    def test_empty_cases_returns_empty_execution_result(self):
        run = replay(self.buggy, [])
        self.assertEqual(run.results, [])
        self.assertIsNotNone(run.coverage)
        self.assertGreaterEqual(run.elapsed_s, 0.0)

    def test_fail_verdict_checks_both_type_and_value(self):
        sample = replace(self.buggy, target=f"{__name__}._target_with_type_and_value_mismatch")
        cases = [
            Case("grade", "buggy", {"score": 50}, ("manual",)),
            Case("grade", "buggy", {"score": 60}, ("check",)),
            Case("grade", "buggy", {"score": 80}, ("manual",)),
            Case("grade", "buggy", {"score": 90}, ("manual",)),
        ]
        run = replay(sample, cases)
        self.assertEqual([r.verdict for r in run.results], ["fail", "fail", "fail", "pass"])
        self.assertEqual([r.actual for r in run.results], [0, 1, False, True])
        self.assertEqual([r.expected for r in run.results], [False, True, True, True])
        self.assertTrue(all(r.error is None for r in run.results))

    def test_target_other_exception_records_error_and_continues(self):
        sample = replace(self.buggy, target=f"{__name__}._target_raises_runtime_error")
        ordered = [self.cases[0], self.cases[2], self.cases[1]]
        run = replay(sample, ordered)
        self.assertEqual([r.verdict for r in run.results], ["pass", "error", "pass"])
        self.assertIsNone(run.results[1].actual)
        self.assertIsNotNone(run.results[1].error)
        self.assertIn("ZeroDivisionError", run.results[1].error)
        self.assertIn("division by zero at boundary", run.results[1].error)
        self.assertIn("60", run.results[1].error)
        self.assertIs(run.results[2].actual, True)

    def test_invalid_case_metadata_or_domain_raises_value_error(self):
        bad_cases = [
            replace(self.cases[0], sample_id="temperature"),
            replace(self.cases[0], variant="fixed"),
            Case("grade", "buggy", {"score": 101}, ("manual",)),
            Case("grade", "buggy", {"score": True}, ("manual",)),
            Case("grade", "buggy", {"wrong": 50}, ("manual",)),
        ]
        for bad in bad_cases:
            with self.subTest(bad=bad), self.assertRaises(ValueError) as ctx:
                replay(self.buggy, [bad])
            self.assertIn("grade/buggy", str(ctx.exception))

    def test_missing_or_non_callable_target_or_oracle_raises_stage_error(self):
        with self.assertRaises(RuntimeError):
            replay(replace(self.buggy, target="samples.grade.no_such_target"), [])
        with self.assertRaises(RuntimeError):
            replay(replace(self.buggy, oracle="samples.grade.no_such_oracle"), [])
        with self.assertRaises(ValueError):
            replay(replace(self.buggy, oracle="invalid_path"), [])
        with self.assertRaises(TypeError):
            replay(replace(self.buggy, oracle=f"{__name__}.NOT_CALLABLE"), [])

    def test_oracle_failure_raises_with_sample_and_args_and_marks_pipeline_stage(self):
        broken_sample = replace(self.buggy, oracle=f"{__name__}._oracle_raises")
        with self.assertRaises(RuntimeError) as ctx:
            replay(broken_sample, [self.cases[0]])
        self.assertIn("grade/buggy", str(ctx.exception))
        self.assertIn("50", str(ctx.exception))

        bad_type_sample = replace(self.buggy, oracle=f"{__name__}._oracle_bad_type")
        with self.assertRaises(TypeError):
            replay(bad_type_sample, [self.cases[0]])

        generation = Mock()
        generation.generate.return_value = GenerationResult([self.cases[0]])
        with patch.dict(sys.modules, {"contractlab.generation": generation}):
            report = run_sample(broken_sample, "manual", 0, 1)
        self.assertEqual(report.failed_stage, "execution")
        self.assertIsNone(report.execution)
        self.assertIn("grade/buggy", report.error)
        self.assertIn("50", report.error)

    def test_replay_does_not_mutate_input_cases_or_args(self):
        ordered = [self.cases[0], self.cases[2], self.cases[1]]
        snapshot = [(c.sample_id, c.variant, dict(c.args), c.sources) for c in ordered]
        replay(self.buggy, ordered)
        after = [(c.sample_id, c.variant, dict(c.args), c.sources) for c in ordered]
        self.assertEqual(after, snapshot)


if __name__ == "__main__":
    unittest.main()
