import unittest

import icontract

from contractlab.generation import generate
from samples import catalog, discount


class DiscountSampleTests(unittest.TestCase):
    def test_fixed_version_matches_oracle_for_all_301_integers(self):
        self.assertEqual(len(range(301)), 301)
        for amount in range(301):
            with self.subTest(amount=amount):
                self.assertEqual(
                    discount.discount_fixed(amount), discount.expected(amount)
                )

    def test_buggy_version_only_disagrees_at_200(self):
        violations = []
        for amount in range(301):
            expected = discount.expected(amount)
            try:
                actual = discount.discount(amount)
            except icontract.ViolationError:
                violations.append(amount)
            else:
                self.assertEqual(actual, expected)
        self.assertEqual(violations, [200])

    def test_catalog_registers_both_versions_with_shared_rule(self):
        registry = catalog()
        buggy = registry["discount", "buggy"]
        fixed = registry["discount", "fixed"]
        self.assertEqual(buggy.domain, {"amount": (0, 300)})
        self.assertEqual(buggy.domain, fixed.domain)
        self.assertEqual(buggy.oracle, fixed.oracle)
        self.assertEqual(buggy.manual_cases, fixed.manual_cases)
        self.assertTrue(buggy.target.endswith("discount"))
        self.assertTrue(fixed.target.endswith("discount_fixed"))

    def test_frozen_manual_inputs_are_generated_in_order(self):
        sample = catalog()["discount", "buggy"]
        generated = generate(sample, "manual", seed=0, limit=10)
        self.assertEqual(
            [case.args["amount"] for case in generated.cases],
            [0, 99, 100, 199, 200, 201, 300],
        )


if __name__ == "__main__":
    unittest.main()
