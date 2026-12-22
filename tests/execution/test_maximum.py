import unittest
from pkgutil import resolve_name

import icontract

from contractlab.analysis import analyze
from contractlab.execution import replay
from contractlab.models import Case
from samples import catalog, maximum


class MaximumTests(unittest.TestCase):
    def test_registered_variants_share_domain_oracle_and_manual_inputs(self):
        samples = catalog()
        for variant, target in (("buggy", maximum.maximum),
                                ("fixed", maximum.maximum_fixed)):
            sample = samples["maximum", variant]
            self.assertIs(resolve_name(sample.target), target)
            self.assertIs(resolve_name(sample.oracle), maximum.expected)
            self.assertEqual(sample.domain, {"a": (-10, 10), "b": (-10, 10)})
            self.assertEqual(
                [(case["a"], case["b"]) for case in sample.manual_cases],
                [
                    (-10, 10),
                    (-5, -1),
                    (-1, -5),
                    (0, 5),
                    (5, 0),
                    (10, -10),
                    (3, 3),
                    (10, 10),
                ],
            )
            self.assertEqual(len(analyze(sample).branches), 2)
            for a, b in ((-11, 0), (0, 11), (11, -11)):
                with self.assertRaises(icontract.ViolationError):
                    target(a, b)

    def test_exhaustive_441_inputs_only_violate_on_21_equal_pairs(self):
        total = 0
        violations = []
        for a in range(-10, 11):
            for b in range(-10, 11):
                total += 1
                expected_val = maximum.expected(a, b)
                actual_fixed = maximum.maximum_fixed(a, b)
                self.assertIs(type(actual_fixed), int)
                self.assertEqual(actual_fixed, expected_val)
                try:
                    actual_buggy = maximum.maximum(a, b)
                    self.assertIs(type(actual_buggy), int)
                    self.assertEqual(actual_buggy, expected_val)
                except icontract.ViolationError:
                    violations.append((a, b))
        self.assertEqual(total, 441)
        self.assertEqual(violations, [(x, x) for x in range(-10, 11)])
        self.assertEqual(len(violations), 21)

    def test_replay_on_maximum_manual_cases(self):
        samples = catalog()
        buggy = samples["maximum", "buggy"]
        fixed = samples["maximum", "fixed"]

        buggy_cases = [Case("maximum", "buggy", args, ("manual",)) for args in buggy.manual_cases]
        buggy_run = replay(buggy, buggy_cases)
        self.assertEqual(
            [r.verdict for r in buggy_run.results],
            ["pass", "pass", "pass", "pass", "pass", "pass", "violation", "violation"],
        )

        fixed_cases = [Case("maximum", "fixed", args, ("manual",)) for args in fixed.manual_cases]
        fixed_run = replay(fixed, fixed_cases)
        self.assertEqual([r.verdict for r in fixed_run.results], ["pass"] * len(fixed_cases))
        self.assertEqual(len(fixed_run.coverage.executed_branches), 4)
        self.assertEqual(fixed_run.coverage.missing_branches, [])


if __name__ == "__main__":
    unittest.main()
