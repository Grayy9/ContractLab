import json
import unittest
from pathlib import Path
from pkgutil import resolve_name

import icontract

from contractlab.models import Case
from samples import catalog, grade


class GradeTests(unittest.TestCase):
    def test_boundary_is_only_disagreement(self):
        violations = []
        for score in range(101):
            expected = grade.expected(score)
            self.assertEqual(grade.is_pass_fixed(score), expected)
            try:
                self.assertEqual(grade.is_pass(score), expected)
            except icontract.ViolationError:
                violations.append(score)
        self.assertEqual(violations, [60])

    def test_catalog_and_fixture(self):
        sample = catalog()["grade", "buggy"]
        path = Path(__file__).parent / "fixtures" / "grade.json"
        rows = json.loads(path.read_text(encoding="utf-8"))
        cases = [Case(**{**row, "sources": tuple(row["sources"])}) for row in rows]
        self.assertIs(resolve_name(sample.target), grade.is_pass)
        self.assertEqual(tuple(case.args for case in cases[:2]), sample.manual_cases)
        self.assertTrue(all(sample.accepts(case.args) for case in cases))
        self.assertEqual([resolve_name(sample.oracle)(**case.args) for case in cases],
                         [False, True, True])

    def test_domain_requires_exact_integer_parameters(self):
        sample = catalog()["grade", "fixed"]
        for args in ({}, {"x": 60}, {"score": 101}, {"score": True}, {"score": 0, "x": 1}):
            self.assertFalse(sample.accepts(args))
        with self.assertRaises(icontract.ViolationError):
            grade.is_pass_fixed(-1)
