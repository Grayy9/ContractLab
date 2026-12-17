import unittest
from dataclasses import replace

from contractlab.generation import generate
from contractlab.generation.inputs import manual_cases
from samples import catalog


class ManualInputTests(unittest.TestCase):
    def setUp(self):
        self.grade = catalog()["grade", "buggy"]

    def test_grade_manual_inputs_keep_order_and_source(self):
        result = manual_cases(self.grade, 10)
        self.assertEqual([case.args["score"] for case in result], [50, 80])
        self.assertTrue(all(case.sources == ("manual",) for case in result))
        self.assertTrue(all(case.sample_id == "grade" for case in result))
        self.assertTrue(all(case.variant == "buggy" for case in result))

    def test_manual_budget_stops_at_limit(self):
        result = manual_cases(self.grade, 1)
        self.assertEqual([case.args for case in result], [{"score": 50}])

    def test_manual_skips_invalid_values_and_normalizes_duplicate_keys(self):
        sample = replace(
            self.grade,
            domain={"left": (-2, 2), "right": (0, 2)},
            manual_cases=(
                {"right": 1, "left": -2},
                {"left": -2, "right": 1},
                {"left": True, "right": 0},
                {"wrong": 0, "right": 0},
                {"left": 3, "right": 0},
                {"left": 0, "right": 0},
            ),
        )
        result = manual_cases(sample, 10)
        self.assertEqual(
            [case.args for case in result],
            [{"left": -2, "right": 1}, {"left": 0, "right": 0}],
        )
        self.assertTrue(all(list(case.args) == ["left", "right"] for case in result))

    def test_manual_exhausts_three_valid_inputs_before_large_budget(self):
        sample = replace(
            self.grade,
            domain={"value": (0, 2)},
            manual_cases=({"value": 2}, {"value": 2}, {"value": 0}, {"value": 1}),
        )
        result = manual_cases(sample, 10)
        self.assertEqual([case.args["value"] for case in result], [2, 0, 1])

    def test_generate_records_time_and_empty_diagnostics(self):
        result = generate(self.grade, "manual", seed=7, limit=10)
        self.assertEqual(result.diagnostics, [])
        self.assertIsInstance(result.elapsed_s, float)
        self.assertGreaterEqual(result.elapsed_s, 0.0)

    def test_generate_rejects_invalid_request_settings(self):
        for args in (
            ("bogus", 0, 1),
            ("manual", -1, 1),
            ("manual", True, 1),
            ("manual", 0, 0),
            ("manual", 0, True),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                generate(self.grade, *args)


if __name__ == "__main__":
    unittest.main()
