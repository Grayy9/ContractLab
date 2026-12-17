from pathlib import Path
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from contractlab.generation.cover import cover_cases, cover_command
from samples import catalog


class CoverInvocationTests(unittest.TestCase):
    def setUp(self):
        self.grade = catalog()["grade", "buggy"]

    def test_command_uses_utf8_dictionary_output_and_bounded_timeout(self):
        self.assertEqual(
            cover_command(self.grade),
            [
                sys.executable,
                "-X",
                "utf8",
                "-m",
                "crosshair",
                "cover",
                "--example_output_format",
                "arg_dictionary",
                "--per_condition_timeout",
                "2",
                "samples.grade.is_pass",
            ],
        )

    def test_runner_receives_independent_arguments_and_utf8_options(self):
        runner = Mock(return_value=SimpleNamespace(returncode=0, stdout="", stderr=""))
        result = cover_cases(self.grade, runner=runner)
        self.assertEqual(result.cases, [])
        self.assertEqual(result.diagnostics[0].status, "ok")
        args, kwargs = runner.call_args
        self.assertEqual(args[0], cover_command(self.grade))
        self.assertTrue(kwargs["capture_output"])
        self.assertTrue(kwargs["text"])
        self.assertEqual(kwargs["encoding"], "utf-8")
        self.assertEqual(kwargs["errors"], "replace")
        self.assertEqual(kwargs["timeout"], 10.0)
        self.assertEqual(kwargs["cwd"], Path(__file__).resolve().parents[2])
        self.assertFalse(kwargs["check"])

    def test_nonzero_exit_is_error_and_raw_streams_are_kept(self):
        runner = Mock(
            return_value=SimpleNamespace(
                returncode=2, stdout="partial out", stderr="import exploded"
            )
        )
        result = cover_cases(self.grade, runner=runner)
        self.assertEqual(result.cases, [])
        self.assertEqual([item.status for item in result.diagnostics], ["error"])
        self.assertIn("退出码: 2", result.diagnostics[0].message)
        self.assertIn("partial out", result.diagnostics[0].message)
        self.assertIn("import exploded", result.diagnostics[0].message)

    def test_timeout_keeps_partial_bytes_as_timeout_diagnostic(self):
        def timeout(*_args, **kwargs):
            raise subprocess.TimeoutExpired(
                kwargs, 10, output=b"half", stderr=b"slow"
            )

        result = cover_cases(self.grade, runner=timeout)
        self.assertEqual(result.cases, [])
        self.assertEqual(result.diagnostics[0].status, "timeout")
        self.assertIn("TimeoutExpired", result.diagnostics[0].message)
        self.assertIn("half", result.diagnostics[0].message)
        self.assertIn("slow", result.diagnostics[0].message)

    def test_launch_failure_is_an_error_diagnostic(self):
        def fail(*_args, **_kwargs):
            raise OSError("cannot launch crosshair")

        result = cover_cases(self.grade, runner=fail)
        self.assertEqual(result.diagnostics[0].status, "error")
        self.assertIn("OSError: cannot launch crosshair", result.diagnostics[0].message)


if __name__ == "__main__":
    unittest.main()
