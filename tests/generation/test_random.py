import random
import unittest
from dataclasses import replace

from contractlab.generation import generate
from contractlab.generation.inputs import random_cases
from samples import catalog


class RandomInputTests(unittest.TestCase):
    def setUp(self):
        self.grade = catalog()["grade", "buggy"]

    def test_same_seed_produces_the_same_ordered_inputs(self):
        first = generate(self.grade, "random", seed=23, limit=10)
        second = generate(self.grade, "random", seed=23, limit=10)
        self.assertEqual(first.cases, second.cases)
        self.assertEqual(len(first.cases), 10)
        self.assertEqual(len({case.args["score"] for case in first.cases}), 10)
        self.assertTrue(all(case.sources == ("random",) for case in first.cases))

    def test_different_seed_changes_the_order(self):
        first = random_cases(self.grade, seed=0, limit=10)
        second = random_cases(self.grade, seed=1, limit=10)
        self.assertNotEqual(first, second)

    def test_domain_does_not_modify_the_module_random_stream(self):
        random.seed(2026)
        expected = [random.random() for _ in range(5)]
        random.seed(2026)
        random_cases(self.grade, seed=99, limit=10)
        self.assertEqual([random.random() for _ in range(5)], expected)

    def test_two_parameters_include_negative_values_and_use_declared_key_order(self):
        sample = replace(
            self.grade,
            domain={"left": (-2, 1), "right": (0, 2)},
            manual_cases=(),
        )
        result = random_cases(sample, seed=4, limit=100)
        pairs = {(case.args["left"], case.args["right"]) for case in result}
        expected = {(left, right) for left in range(-2, 2) for right in range(3)}
        self.assertEqual(len(result), 12)
        self.assertEqual(pairs, expected)
        self.assertTrue(any(case.args["left"] < 0 for case in result))
        self.assertTrue(all(list(case.args) == ["left", "right"] for case in result))

    def test_exhausts_three_valid_combinations_before_large_budget(self):
        sample = replace(
            self.grade,
            domain={"value": (0, 2)},
            manual_cases=(),
        )
        result = random_cases(sample, seed=0, limit=10)
        self.assertEqual(len(result), 3)
        self.assertEqual({case.args["value"] for case in result}, {0, 1, 2})

    def test_budget_truncates_the_random_sample(self):
        result = random_cases(self.grade, seed=8, limit=3)
        self.assertEqual(len(result), 3)
        self.assertEqual(len({case.args["score"] for case in result}), 3)


if __name__ == "__main__":
    unittest.main()
