from dataclasses import replace
from inspect import signature
import unittest

from contractlab.generation.check import parse_check_text, parse_counterexample
from samples import catalog


def weighted(value: int, bias: int = 0) -> int:
    return value + bias


class CounterexampleParsingTests(unittest.TestCase):
    def setUp(self):
        self.grade = catalog()["grade", "buggy"]

    def test_buggy_grade_counterexample_is_extracted(self):
        line = (
            r"samples\grade.py:17: error: false when calling "
            "is_pass(60) (which returns False)"
        )
        cases, diagnostics = parse_check_text(self.grade, line)
        self.assertEqual(diagnostics, [])
        self.assertEqual([case.args for case in cases], [{"score": 60}])
        self.assertEqual(cases[0].sources, ("check",))

    def test_negative_integer_is_preserved(self):
        sample = replace(self.grade, domain={"score": (-10, 10)})
        line = "grade.py:17: error: false when calling is_pass(-3) (which returns False)"
        cases, diagnostics = parse_check_text(sample, line)
        self.assertEqual(diagnostics, [])
        self.assertEqual(cases[0].args, {"score": -3})

    def test_multiple_positional_arguments_map_to_domain_order(self):
        sample = replace(
            self.grade,
            target=f"{__name__}.weighted",
            domain={"value": (-5, 5), "bias": (-5, 5)},
            manual_cases=(),
        )
        line = "demo.py:1: error: false when calling weighted(-2, 3)"
        cases, diagnostics = parse_check_text(sample, line)
        self.assertEqual(diagnostics, [])
        self.assertEqual(cases[0].args, {"value": -2, "bias": 3})

    def test_mixed_positional_and_keyword_arguments_are_bound_by_signature(self):
        sample = replace(
            self.grade,
            target=f"{__name__}.weighted",
            domain={"value": (-5, 5), "bias": (-5, 5)},
            manual_cases=(),
        )
        line = "demo.py:1: error: false when calling weighted(-2, bias=-4)"
        cases, diagnostics = parse_check_text(sample, line)
        self.assertEqual(diagnostics, [])
        self.assertEqual(cases[0].args, {"value": -2, "bias": -4})

    def test_keyword_only_style_call_is_bound_to_declared_parameters(self):
        sample = replace(
            self.grade,
            target=f"{__name__}.weighted",
            domain={"value": (-5, 5), "bias": (-5, 5)},
            manual_cases=(),
        )
        mapped = parse_counterexample(
            sample,
            "false when calling weighted(value=1, bias=2) (which returns 3)",
            target_name="weighted",
            target_signature=signature(weighted),
        )
        self.assertEqual(mapped, {"value": 1, "bias": 2})

    def test_invalid_and_out_of_domain_lines_keep_raw_text_and_other_cases(self):
        bad = [
            "demo.py:1: error: false when calling is_pass(101)",
            "demo.py:2: error: false when calling is_pass(True)",
            "demo.py:3: error: false when calling other(60)",
            "demo.py:4: error: false when calling is_pass(score)",
            "demo.py:5: error: Not confirmed.",
        ]
        stdout = "\n".join(
            (bad[0], bad[1], "demo.py:9: error: false when calling is_pass(60)", *bad[2:])
        )
        cases, diagnostics = parse_check_text(self.grade, stdout)
        self.assertEqual([case.args["score"] for case in cases], [60])
        self.assertEqual(len(diagnostics), 5)
        self.assertTrue(all(item.status == "error" for item in diagnostics))
        for original, diagnostic in zip((bad[0], bad[1], bad[2], bad[3], bad[4]), diagnostics):
            with self.subTest(original=original):
                self.assertIn(f"原文：{original}", diagnostic.message)

    def test_informational_confirmation_lines_are_not_counterexamples(self):
        stdout = (
            r"samples\grade.py:19: info: Confirmed over all paths."
            "\n"
            r"samples\grade.py:20: info: Not confirmed."
        )
        cases, diagnostics = parse_check_text(self.grade, stdout)
        self.assertEqual(cases, [])
        self.assertEqual(diagnostics, [])


if __name__ == "__main__":
    unittest.main()
