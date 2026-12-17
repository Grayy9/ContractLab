from dataclasses import replace
import importlib.util
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from contractlab.generation.cover import cover_cases, parse_cover_text
from samples import catalog


class CoverParsingTests(unittest.TestCase):
    def setUp(self):
        self.grade = catalog()["grade", "buggy"]

    def test_valid_dictionary_lines_become_cover_cases_in_output_order(self):
        cases, diagnostics = parse_cover_text(
            self.grade, '{"score": 0}\n{"score": 62}\n{"score": 60}\n'
        )
        self.assertEqual(diagnostics, [])
        self.assertEqual(
            [case.args["score"] for case in cases],
            [0, 62, 60],
        )
        self.assertTrue(all(case.sources == ("cover",) for case in cases))
        self.assertTrue(all(case.variant == "buggy" for case in cases))

    def test_two_parameters_and_negative_integers_keep_domain_key_order(self):
        sample = replace(
            self.grade,
            domain={"left": (-3, 3), "right": (-2, 2)},
            manual_cases=(),
        )
        cases, diagnostics = parse_cover_text(
            sample, '{"right": -2, "left": -3}\n{"left": 2, "right": 1}\n'
        )
        self.assertEqual(diagnostics, [])
        self.assertEqual(
            [case.args for case in cases],
            [{"left": -3, "right": -2}, {"left": 2, "right": 1}],
        )

    def test_bad_lines_are_isolated_and_retain_original_text(self):
        malformed = "{score: 60}"
        not_dictionary = '["score", 60]'
        wrong_key = '{"points": 60}'
        boolean = '{"score": True}'
        outside = '{"score": 101}'
        stdout = "\n".join(
            (
                '{"score": 50}',
                malformed,
                not_dictionary,
                '{"score": 80}',
                wrong_key,
                boolean,
                outside,
                "",
            )
        )
        cases, diagnostics = parse_cover_text(self.grade, stdout)
        self.assertEqual([case.args["score"] for case in cases], [50, 80])
        self.assertEqual(len(diagnostics), 5)
        self.assertTrue(all(item.tool == "cover" for item in diagnostics))
        self.assertTrue(all(item.status == "error" for item in diagnostics))
        for original, diagnostic in zip(
            (malformed, not_dictionary, wrong_key, boolean, outside), diagnostics
        ):
            with self.subTest(original=original):
                self.assertIn(f"原文：{original}", diagnostic.message)

    def test_duplicate_arguments_are_ignored_after_key_normalization(self):
        sample = replace(
            self.grade,
            domain={"left": (-1, 1), "right": (0, 1)},
            manual_cases=(),
        )
        cases, diagnostics = parse_cover_text(
            sample,
            '{"right": 1, "left": -1}\n{"left": -1, "right": 1}\n',
        )
        self.assertEqual(len(cases), 1)
        self.assertEqual(diagnostics, [])

    def test_raw_success_and_line_errors_are_both_preserved(self):
        runner = Mock(
            return_value=SimpleNamespace(
                returncode=0,
                stdout='{"score": 60}\nnot a dictionary\n',
                stderr="progress on stderr",
            )
        )
        result = cover_cases(self.grade, runner=runner)
        self.assertEqual([case.args["score"] for case in result.cases], [60])
        self.assertEqual(
            [item.status for item in result.diagnostics], ["ok", "error"]
        )
        self.assertIn('{"score": 60}', result.diagnostics[0].message)
        self.assertIn("progress on stderr", result.diagnostics[0].message)
        self.assertIn("not a dictionary", result.diagnostics[1].message)

    @unittest.skipUnless(
        importlib.util.find_spec("crosshair") is not None,
        "CrossHair is not installed in this interpreter",
    )
    def test_real_grade_sample_returns_only_legal_cover_cases(self):
        result = cover_cases(self.grade)
        self.assertEqual(result.diagnostics[0].status, "ok")
        self.assertTrue(result.cases)
        self.assertTrue(
            all(
                case.sources == ("cover",)
                and self.grade.accepts(case.args)
                for case in result.cases
            )
        )


if __name__ == "__main__":
    unittest.main()
