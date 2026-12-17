import io
import json
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from importlib import import_module
from pathlib import Path
from unittest.mock import Mock, patch

from contractlab.batch import save_batch
from contractlab.cli import EXPERIMENT_SAMPLES, main
from contractlab.models import Case, CaseResult, Diagnostic, ExecutionResult, GenerationResult
from contractlab.pipeline import run_sample
from samples import catalog


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stdout = self.enterContext(redirect_stdout(io.StringIO()))
        self.stderr = self.enterContext(redirect_stderr(io.StringIO()))
        self.generation, self.execution, self.reporting = Mock(), Mock(), Mock()
        self.generation.generate.side_effect = self.generate
        self.execution.replay.side_effect = self.replay
        self.enterContext(patch.dict(sys.modules, {
            "contractlab.generation": self.generation,
            "contractlab.execution": self.execution,
            "contractlab.reporting": self.reporting,
        }))

    @staticmethod
    def generate(sample, strategy, seed, limit):
        source = "cover" if strategy == "symbolic" else strategy
        return GenerationResult([Case(sample.sample_id, sample.variant, {"score": 50}, (source,))])

    @staticmethod
    def replay(sample, cases):
        return ExecutionResult([CaseResult(case, False, False, "pass") for case in cases])

    def fail_first_replay(self, sample, cases):
        self.execution.replay.side_effect = self.replay
        raise RuntimeError("broken replay")

    def manifest(self):
        paths = list(self.root.glob("*/manifest.json"))
        self.assertEqual(len(paths), 1)
        return json.loads(paths[0].read_text(encoding="utf-8"))

    def test_static_mode_does_not_generate_or_export(self):
        self.assertEqual(main(["--analyze", "--variant", "both", "--output", str(self.root)]), 0)
        for text in ("score > 60", "score >= 60", "require", "ensure"):
            self.assertIn(text, self.stdout.getvalue())
        self.generation.generate.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))

    def test_unrelated_import_failure_only_blocks_requests_for_the_missing_sample(self):
        def load(name):
            if name == "samples.temperature":
                raise RuntimeError("sample import failed")
            return import_module(name)

        with patch("samples.import_module", side_effect=load):
            self.assertEqual(main(["--analyze", "--sample", "grade"]), 0)
            self.assertIn("is_pass", self.stdout.getvalue())
            self.assertIn("samples.temperature", self.stderr.getvalue())
            self.assertIn("sample import failed", self.stderr.getvalue())
            with self.assertRaises(SystemExit) as error:
                main(["--sample", "temperature", "--output", str(self.root)])
        self.assertEqual(error.exception.code, 2)
        self.assertIn("缺少样本 temperature/buggy", self.stderr.getvalue())
        self.generation.generate.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))

    def test_experiment_plan_runs_ten_seeds_per_sample_and_skips_grade(self):
        # Use the same registered source under five IDs to test only orchestration.
        registry = catalog()
        for name in EXPERIMENT_SAMPLES:
            for variant in ("buggy", "fixed"):
                registry[name, variant] = replace(registry["grade", variant], sample_id=name)
        self.execution.replay.side_effect = self.fail_first_replay
        with patch("contractlab.cli.catalog", return_value=registry):
            code = main(["--experiment", "--output", str(self.root)])
        self.assertEqual(code, 1)
        self.assertEqual(self.generation.generate.call_count, 60)
        self.assertEqual(self.reporting.export_report.call_count, 120)
        data = self.manifest()
        self.assertTrue(data["finished"])
        self.assertIn("coverage", data["dependencies"])
        self.assertIn("commit", data)
        runs = data["runs"]
        self.assertEqual(runs[0]["failed_stage"], "execution")
        self.assertTrue(all(not r["failed_stage"] for r in runs[1:]))
        self.assertTrue(all(r["case_count"] == 1 for r in runs))
        self.assertEqual({r["sample_id"] for r in runs}, set(EXPERIMENT_SAMPLES))
        self.assertEqual(len({r["run_id"] for r in runs}), 120)
        self.assertEqual(Counter(r["strategy"] for r in runs), {"random": 100, "manual": 10, "symbolic": 10})
        self.assertEqual({r["seed"] for r in runs if r["strategy"] == "random"}, set(range(10)))
        for buggy, fixed in zip(runs[::2], runs[1::2], strict=True):
            self.assertEqual(buggy["pair_id"], fixed["pair_id"])
            self.assertEqual(buggy["limit"], 10)
            self.assertEqual((buggy["variant"], fixed["variant"]), ("buggy", "fixed"))

    def test_empty_symbolic_pair_exits_with_failure_and_preserves_both_records(self):
        timeout = Diagnostic("cover", "timeout", "deadline")
        self.generation.generate.side_effect = [GenerationResult([], [timeout])]
        code = main(["--strategy", "symbolic", "--variant", "both", "--output", str(self.root)])
        self.assertEqual(code, 1)
        data = self.manifest()
        self.assertTrue(data["finished"])
        first, second = data["runs"]
        self.assertEqual(first["pair_id"], second["pair_id"])
        self.assertEqual([r["failed_stage"] for r in data["runs"]], ["generation", "generation"])
        self.assertEqual([r["case_count"] for r in data["runs"]], [0, 0])
        self.assertIn("cover", self.stderr.getvalue())
        self.assertIn("timeout", self.stderr.getvalue())

    def test_export_failure_preserves_original_error_and_partial_data(self):
        self.reporting.export_report.side_effect = OSError("cannot write report")
        self.execution.replay.side_effect = self.fail_first_replay
        self.assertEqual(main(["--variant", "both", "--output", str(self.root)]), 1)
        first, second = self.manifest()["runs"]
        self.assertEqual(first["failed_stage"], "execution")
        self.assertIn("broken replay", first["error"])
        self.assertIn("cannot write report", first["export_error"])
        self.assertIsNotNone(first["snapshot"]["analysis"])
        self.assertEqual(second["failed_stage"], "reporting")
        self.assertIsNotNone(second["snapshot"]["execution"])

    def test_generator_exception_leaves_count_unknown(self):
        self.generation.generate.side_effect = RuntimeError("generator unavailable")
        self.assertEqual(main(["--output", str(self.root)]), 1)
        entry, = self.manifest()["runs"]
        self.assertEqual(entry["failed_stage"], "generation")
        self.assertIsNone(entry["case_count"])

    def test_interruption_keeps_saved_rounds(self):
        def interrupted():
            yield (run_sample(catalog()["grade", "buggy"], "manual", 0, 10),)
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            save_batch(interrupted(), self.root)
        data = self.manifest()
        self.assertFalse(data["finished"])
        self.assertEqual(len(data["runs"]), 1)
        self.assertIsNone(data["runs"][0]["pair_id"])

    def test_missing_experiment_samples_and_invalid_arguments_create_no_outputs(self):
        with patch("contractlab.cli.catalog", return_value={}):
            for flags in (["--experiment"], ["--experiment", "--seed", "5"], ["--limit", "0"]):
                with self.assertRaises(SystemExit) as error:
                    main([*flags, "--output", str(self.root)])
                self.assertEqual(error.exception.code, 2)
        self.assertFalse(list(self.root.iterdir()))
