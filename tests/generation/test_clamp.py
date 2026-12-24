import unittest

import icontract

from contractlab.generation import generate
from samples import catalog, clamp


class ClampSampleTests(unittest.TestCase):
    def test_fixed_version_matches_oracle_for_all_201_integers(self):
        self.assertEqual(len(range(-50, 151)), 201)
        for value in range(-50, 151):
            with self.subTest(value=value):
                self.assertEqual(clamp.clamp_fixed(value), clamp.expected(value))

    def test_buggy_version_violates_upper_limit_for_101_through_150(self):
        violations = []
        for value in range(-50, 151):
            expected = clamp.expected(value)
            try:
                actual = clamp.clamp(value)
            except icontract.ViolationError:
                violations.append(value)
            else:
                self.assertEqual(actual, expected)
        self.assertEqual(violations, list(range(101, 151)))

    def test_specification_boundaries(self):
        for value, expected in (
            (-50, -10),
            (-11, -10),
            (-10, -10),
            (0, 0),
            (99, 99),
            (100, 100),
            (101, 100),
            (150, 100),
        ):
            with self.subTest(value=value):
                self.assertEqual(clamp.clamp_fixed(value), expected)

    def test_catalog_registers_both_versions_with_shared_rule(self):
        registry = catalog()
        buggy = registry["clamp", "buggy"]
        fixed = registry["clamp", "fixed"]
        self.assertEqual(buggy.domain, {"value": (-50, 150)})
        self.assertEqual(buggy.domain, fixed.domain)
        self.assertEqual(buggy.oracle, fixed.oracle)
        self.assertEqual(buggy.manual_cases, fixed.manual_cases)
        self.assertTrue(buggy.target.endswith("clamp"))
        self.assertTrue(fixed.target.endswith("clamp_fixed"))

    def test_frozen_manual_inputs_are_generated_in_order(self):
        sample = catalog()["clamp", "buggy"]
        generated = generate(sample, "manual", seed=0, limit=20)
        self.assertEqual(
            [case.args["value"] for case in generated.cases],
            [-50, -11, -10, 0, 99, 100, 101, 150],
        )


if __name__ == "__main__":
    unittest.main()
