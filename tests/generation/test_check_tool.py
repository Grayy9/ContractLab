import importlib.util
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from contractlab.generation.check import check_cases, check_command
from samples import catalog


class CheckProcessTests(unittest.TestCase):
    def setUp(self):
        registry = catalog()
        self.buggy = registry["grade", "buggy"]
        self.fixed = registry["grade", "fixed"]

    def test_command_requests_icontract_checks_and_supports_both_outcomes(self):
        self.assertEqual(
            check_command(self.buggy),
            [
                sys.executable,
                "-X",
                "utf8",
                "-m",
                "crosshair",
                "check",
                "--analysis_kind",
                "icontract",
                "--report_all",
                "--per_condition_timeout",
                "2",
                "samples.grade.is_pass",
            ],
        )
        self.assertIn("--report_all", check_command(self.fixed))

    def test_exit_one_with_error_line_is_counterexample_and_keeps_raw_output(self):
        raw = (
            "progress\n"
            "samples\\grade.py:17: error: false when calling "
            "is_pass(60) (which returns False)\n"
        )
        runner = Mock(return_value=SimpleNamespace(returncode=1, stdout=raw, stderr=""))
        result = check_cases(self.buggy, runner=runner)
        self.assertEqual([case.args["score"] for case in result.cases], [60])
        self.assertEqual(result.cases[0].sources, ("check",))
        self.assertEqual(result.diagnostics[0].status, "counterexample")
        self.assertIn(raw, result.diagnostics[0].message)
        self.assertIn("退出码: 1", result.diagnostics[0].message)

    def test_confirmed_exit_zero_is_ok(self):
        stdout = "samples\\grade.py:19: info: Confirmed over all paths.\n"
        runner = Mock(
            return_value=SimpleNamespace(returncode=0, stdout=stdout, stderr="")
        )
        result = check_cases(self.fixed, runner=runner)
        self.assertEqual(result.cases, [])
        self.assertEqual([item.status for item in result.diagnostics], ["ok"])
        self.assertIn("Confirmed over all paths.", result.diagnostics[0].message)

    def test_not_confirmed_is_a_distinct_unknown_result(self):
        stdout = "samples\\grade.py:19: info: Not confirmed.\n"
        runner = Mock(
            return_value=SimpleNamespace(returncode=0, stdout=stdout, stderr="")
        )
        result = check_cases(self.buggy, runner=runner)
        self.assertEqual(result.cases, [])
        self.assertEqual(
            [item.status for item in result.diagnostics], ["unknown"]
        )
        self.assertIn("Not confirmed.", result.diagnostics[0].message)

    def test_timeout_is_recorded_with_partial_streams(self):
        def timeout(*_args, **_kwargs):
            raise subprocess.TimeoutExpired(
                "crosshair", 10, output="partial out", stderr="partial err"
            )

        result = check_cases(self.buggy, runner=timeout)
        self.assertEqual(result.cases, [])
        self.assertEqual([item.status for item in result.diagnostics], ["timeout"])
        self.assertIn("TimeoutExpired", result.diagnostics[0].message)
        self.assertIn("partial out", result.diagnostics[0].message)
        self.assertIn("partial err", result.diagnostics[0].message)

    def test_launch_failure_is_recorded_as_error(self):
        def fail(*_args, **_kwargs):
            raise OSError("python executable missing")

        result = check_cases(self.buggy, runner=fail)
        self.assertEqual(result.cases, [])
        self.assertEqual([item.status for item in result.diagnostics], ["error"])
        self.assertIn(
            "OSError: python executable missing", result.diagnostics[0].message
        )

    def test_abnormal_exit_and_unparseable_exit_one_are_errors(self):
        for returncode, stdout in ((3, ""), (1, "samples\\grade.py:17: error: unknown")):
            with self.subTest(returncode=returncode, stdout=stdout):
                runner = Mock(
                    return_value=SimpleNamespace(
                        returncode=returncode, stdout=stdout, stderr=""
                    )
                )
                result = check_cases(self.buggy, runner=runner)
                self.assertEqual(result.cases, [])
                self.assertEqual(result.diagnostics[0].status, "error")
                self.assertIn(f"退出码: {returncode}", result.diagnostics[0].message)

    @unittest.skipUnless(
        importlib.util.find_spec("crosshair") is not None,
        "CrossHair is not installed in this interpreter",
    )
    def test_real_buggy_and_fixed_grade_samples(self):
        buggy = check_cases(self.buggy)
        self.assertEqual(buggy.diagnostics[0].status, "counterexample")
        self.assertIn(60, [case.args["score"] for case in buggy.cases])
        self.assertTrue(all(case.sources == ("check",) for case in buggy.cases))

        fixed = check_cases(self.fixed)
        self.assertEqual(fixed.cases, [])
        self.assertEqual(fixed.diagnostics[0].status, "ok")


if __name__ == "__main__":
    unittest.main()
