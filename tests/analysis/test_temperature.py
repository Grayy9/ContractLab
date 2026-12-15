import unittest
from pkgutil import resolve_name

import icontract

from contractlab.analysis import analyze
from samples import catalog, temperature


class TemperatureTests(unittest.TestCase):
    def test_registered_variants_share_domain_oracle_and_manual_inputs(self):
        samples = catalog()
        for variant, target in (("buggy", temperature.is_comfortable),
                                ("fixed", temperature.is_comfortable_fixed)):
            sample = samples["temperature", variant]
            self.assertIs(resolve_name(sample.target), target)
            self.assertIs(resolve_name(sample.oracle), temperature.expected)
            self.assertEqual(sample.domain, {"celsius": (-30, 50)})
            self.assertEqual([case["celsius"] for case in sample.manual_cases],
                             [-30, 17, 18, 22, 26, 27, 50])
            self.assertEqual(len(analyze(sample).branches), 2)
            for celsius in (-31, 51):
                with self.assertRaises(icontract.ViolationError):
                    target(celsius)

    def test_upper_endpoint_is_the_only_violation(self):
        violations = []
        for celsius in range(-30, 51):
            expected = temperature.expected(celsius)
            self.assertIs(temperature.is_comfortable_fixed(celsius), expected)
            try:
                self.assertIs(temperature.is_comfortable(celsius), expected)
            except icontract.ViolationError:
                violations.append(celsius)
        self.assertEqual(violations, [26])
