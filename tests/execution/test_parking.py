import unittest
from pkgutil import resolve_name

import icontract

from contractlab.analysis import analyze
from contractlab.execution import replay
from contractlab.models import Case
from samples import catalog, parking


class ParkingTests(unittest.TestCase):
    def test_registered_variants_share_domain_oracle_and_manual_inputs(self):
        samples = catalog()
        for variant, target in (("buggy", parking.parking_fee),
                                ("fixed", parking.parking_fee_fixed)):
            sample = samples["parking", variant]
            self.assertIs(resolve_name(sample.target), target)
            self.assertIs(resolve_name(sample.oracle), parking.expected)
            self.assertEqual(sample.domain, {"minutes": (0, 240)})
            self.assertEqual(
                [case["minutes"] for case in sample.manual_cases],
                [0, 1, 15, 29, 30, 31, 75, 240],
            )
            self.assertEqual(len(analyze(sample).branches), 1)
            for minutes in (-1, 241):
                with self.assertRaises(icontract.ViolationError):
                    target(minutes)

    def test_spot_checks_and_exhaustive_241_inputs(self):
        self.assertEqual(
            [parking.expected(m) for m in (0, 29, 30, 31)],
            [0, 5, 5, 10],
        )
        violations = []
        for minutes in range(241):
            expected_fee = parking.expected(minutes)
            actual_fixed = parking.parking_fee_fixed(minutes)
            self.assertIs(type(actual_fixed), int)
            self.assertEqual(actual_fixed, expected_fee)
            try:
                actual_buggy = parking.parking_fee(minutes)
                self.assertIs(type(actual_buggy), int)
                self.assertEqual(actual_buggy, expected_fee)
            except icontract.ViolationError:
                violations.append(minutes)
                # Confirm the underlying buggy logic overcharges by exactly 5 yuan.
                self.assertEqual((minutes // 30 + 1) * 5, expected_fee + 5)
        self.assertEqual(violations, [30, 60, 90, 120, 150, 180, 210, 240])
        self.assertEqual(len(violations), 8)

    def test_replay_on_parking_manual_cases(self):
        samples = catalog()
        buggy = samples["parking", "buggy"]
        fixed = samples["parking", "fixed"]

        buggy_cases = [Case("parking", "buggy", args, ("manual",)) for args in buggy.manual_cases]
        buggy_run = replay(buggy, buggy_cases)
        self.assertEqual(
            [r.verdict for r in buggy_run.results],
            ["pass", "pass", "pass", "pass", "violation", "pass", "pass", "violation"],
        )

        fixed_cases = [Case("parking", "fixed", args, ("manual",)) for args in fixed.manual_cases]
        fixed_run = replay(fixed, fixed_cases)
        self.assertEqual([r.verdict for r in fixed_run.results], ["pass"] * len(fixed_cases))


if __name__ == "__main__":
    unittest.main()
