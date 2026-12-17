import sys
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from contractlab.models import Case, CaseResult, Diagnostic, ExecutionResult, GenerationResult
from contractlab.pipeline import run_pair, run_sample
from samples import catalog


def replay_stub(sample, cases):
    return ExecutionResult([CaseResult(case, True, True, "pass") for case in cases])


class PipelineTests(unittest.TestCase):
    def setUp(self):
        samples = catalog()
        self.buggy = samples["grade", "buggy"]
        self.fixed = samples["grade", "fixed"]
        self.generation = Mock()
        self.execution = Mock()
        self.generated = GenerationResult(
            [Case("grade", "buggy", {"score": 60}, ("check", "cover")),
             Case("grade", "buggy", {"score": 0}, ("cover",))],
            [Diagnostic("check", "counterexample", "is_pass(60)")],
            elapsed_s=1.25,
        )
        self.generation.generate.return_value = self.generated
        self.execution.replay.side_effect = replay_stub
        self.enterContext(patch.dict(sys.modules, {
            "contractlab.generation": self.generation,
            "contractlab.execution": self.execution,
        }))

    def test_pair_generates_once_preserving_order_and_independent_arguments(self):
        first, second = run_pair(self.buggy, self.fixed, "symbolic", 4, 2)
        self.generation.generate.assert_called_once_with(self.buggy, "symbolic", 4, 2)
        self.assertEqual(self.execution.replay.call_count, 2)
        self.assertIs(first.generation, self.generated)
        self.assertNotEqual(first.run_id, second.run_id)
        self.assertNotEqual(first.analysis.name, second.analysis.name)
        self.assertEqual(second.generation.diagnostics, [])
        self.assertEqual(second.generation.elapsed_s, 0)
        self.assertEqual(second.generation.cases, [
            replace(case, variant="fixed") for case in first.generation.cases
        ])
        self.assertIsNot(first.generation.cases[0].args, second.generation.cases[0].args)
        self.execution.replay.assert_called_with(self.fixed, second.generation.cases)

    def test_replay_failure_keeps_generation_and_allows_second_version(self):
        self.generated.diagnostics.append(Diagnostic("cover", "timeout", "deadline"))
        fixed_cases = [replace(case, variant="fixed") for case in self.generated.cases]
        self.execution.replay.side_effect = [RuntimeError("replay"), replay_stub(self.fixed, fixed_cases)]
        first, second = run_pair(self.buggy, self.fixed, "symbolic", 0, 10)
        self.assertEqual(first.failed_stage, "execution")
        self.assertEqual(first.generation.diagnostics[1].status, "timeout")
        self.assertIn("RuntimeError: replay", first.error)
        self.assertIsNone(second.failed_stage)
        self.assertIsNotNone(second.execution)

    def test_destructive_replay_does_not_change_the_original_or_paired_inputs(self):
        def replay(sample, cases):
            if sample.variant == "buggy":
                cases.pop(0)
                cases[0].args["score"] = 42
                raise RuntimeError("replay interrupted")
            return replay_stub(sample, cases)

        self.execution.replay.side_effect = replay
        first, second = run_pair(self.buggy, self.fixed, "symbolic", 0, 10)
        for report in (first, second):
            self.assertEqual([case.args["score"] for case in report.generation.cases], [60, 0])

    def test_missing_or_reordered_replay_results_are_a_stage_failure(self):
        for cases in ([], self.generated.cases[::-1]):
            self.execution.replay.side_effect = [replay_stub(self.buggy, cases)]
            report = run_sample(self.buggy, "symbolic", 0, 2)
            self.assertEqual(report.failed_stage, "execution")
            self.assertIsNone(report.execution)
            self.assertEqual(len(report.generation.cases), 2)

    def test_empty_pair_retains_diagnostics_without_replaying_either_version(self):
        diagnostics = [Diagnostic("check", "unknown", "not confirmed"),
                       Diagnostic("cover", "timeout", "deadline")]
        self.generation.generate.return_value = GenerationResult([], diagnostics, elapsed_s=2.5)
        first, second = run_pair(self.buggy, self.fixed, "symbolic", 0, 10)
        for report in (first, second):
            self.assertEqual(report.failed_stage, "generation")
            self.assertIsNotNone(report.analysis)
            self.assertIsNone(report.execution)
        self.assertEqual(first.generation.diagnostics, diagnostics)
        self.assertEqual(first.generation.elapsed_s, 2.5)
        self.assertIn(first.run_id, second.error)
        self.execution.replay.assert_not_called()

    def test_empty_manual_selection_cannot_pass_without_executing_a_case(self):
        self.generation.generate.return_value = GenerationResult([])
        report = run_sample(self.buggy, "manual", 0, 10)
        self.assertEqual(report.failed_stage, "generation")
        self.assertIsNone(report.execution)

    def test_partial_timeout_still_replays_the_available_counterexample(self):
        timeout = Diagnostic("cover", "timeout", "deadline")
        self.generation.generate.return_value = GenerationResult(self.generated.cases[:1], [timeout])
        first, second = run_pair(self.buggy, self.fixed, "symbolic", 0, 10)
        self.assertEqual(first.generation.diagnostics, [timeout])
        for report in (first, second):
            self.assertIsNone(report.failed_stage)
            self.assertEqual([row.case.args for row in report.execution.results], [{"score": 60}])

    def test_failed_generation_never_runs_an_unpaired_fixed_version(self):
        self.generation.generate.side_effect = TimeoutError("timeout")
        first, second = run_pair(self.buggy, self.fixed, "random", 0, 1)
        self.assertEqual(first.failed_stage, "generation")
        self.assertEqual(second.failed_stage, "generation")
        self.assertIsNotNone(second.analysis)
        self.assertIn(first.run_id, second.error)
        self.execution.replay.assert_not_called()
        self.generation.generate.assert_called_once()

    def test_missing_target_stops_before_generation(self):
        report = run_sample(replace(self.buggy, target="samples.grade.missing"), "manual", 0, 2)
        self.assertEqual(report.failed_stage, "analysis")
        self.assertIn("missing", report.error)
        self.generation.generate.assert_not_called()

    def test_invalid_settings_do_not_start_an_experiment(self):
        for params in (("manual", -1, 2), ("random", 0, 0), ("bogus", 0, 1), ("manual", True, 1)):
            with self.subTest(params=params), self.assertRaises(ValueError):
                run_sample(self.buggy, *params)
        with self.assertRaises(ValueError):
            run_pair(self.fixed, self.buggy, "manual", 0, 1)
        self.generation.generate.assert_not_called()
