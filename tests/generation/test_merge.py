from dataclasses import replace
import unittest
from unittest.mock import patch

from contractlab.generation import generate
from contractlab.generation.cover import ToolCandidates
from contractlab.generation.merge import merge_cases
from contractlab.models import Case, Diagnostic
from samples import catalog


def make(score, source):
    return Case("grade", "buggy", {"score": score}, (source,))


class SymbolicMergeTests(unittest.TestCase):
    def setUp(self):
        self.sample = catalog()["grade", "buggy"]

    def test_check_priority_and_source_union_precede_budget_truncation(self):
        result = merge_cases(
            self.sample,
            [make(60, "check")],
            [make(0, "cover"), make(60, "cover"), make(62, "cover")],
            limit=2,
        )
        self.assertEqual(
            [(case.args["score"], case.sources) for case in result],
            [(60, ("check", "cover")), (0, ("cover",))],
        )

    def test_union_is_computed_before_a_one_item_budget(self):
        result = merge_cases(
            self.sample,
            [make(60, "check")],
            [make(0, "cover"), make(60, "cover")],
            limit=1,
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].args, {"score": 60})
        self.assertEqual(result[0].sources, ("check", "cover"))

    def test_order_is_first_occurrence_with_check_group_processed_first(self):
        result = merge_cases(
            self.sample,
            [make(80, "check"), make(60, "check"), make(80, "check")],
            [make(50, "cover"), make(60, "cover"), make(0, "cover")],
            limit=10,
        )
        self.assertEqual(
            [(case.args["score"], case.sources) for case in result],
            [
                (80, ("check",)),
                (60, ("check", "cover")),
                (50, ("cover",)),
                (0, ("cover",)),
            ],
        )

    def test_duplicate_keys_are_canonicalized_across_both_groups(self):
        sample = replace(
            self.sample,
            domain={"left": (-1, 1), "right": (0, 1)},
            manual_cases=(),
        )
        checked = [
            Case("grade", "buggy", {"right": 1, "left": -1}, ("check",))
        ]
        covered = [
            Case("grade", "buggy", {"left": -1, "right": 1}, ("cover",))
        ]
        result = merge_cases(sample, checked, covered, limit=10)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].args, {"left": -1, "right": 1})
        self.assertEqual(result[0].sources, ("check", "cover"))

    def test_symbolic_generation_keeps_both_raw_diagnostics_and_merges(self):
        checked = ToolCandidates(
            [make(60, "check")],
            [Diagnostic("check", "counterexample", "raw check output")],
        )
        covered = ToolCandidates(
            [make(0, "cover"), make(60, "cover"), make(62, "cover")],
            [Diagnostic("cover", "ok", "raw cover output")],
        )
        with (
            patch("contractlab.generation.check_cases", return_value=checked),
            patch("contractlab.generation.cover_cases", return_value=covered),
        ):
            result = generate(self.sample, "symbolic", seed=0, limit=2)
        self.assertEqual(
            [(case.args["score"], case.sources) for case in result.cases],
            [(60, ("check", "cover")), (0, ("cover",))],
        )
        self.assertEqual(
            [diagnostic.message for diagnostic in result.diagnostics],
            ["raw check output", "raw cover output"],
        )
        self.assertGreaterEqual(result.elapsed_s, 0.0)

    def test_one_timeout_preserves_the_other_paths_candidates_and_diagnostics(self):
        covered = ToolCandidates(
            [make(0, "cover"), make(62, "cover")],
            [Diagnostic("cover", "ok", "cover still ran")],
        )
        timed_out = ToolCandidates(
            diagnostics=[Diagnostic("check", "timeout", "check exceeded deadline")]
        )
        with (
            patch("contractlab.generation.check_cases", return_value=timed_out),
            patch("contractlab.generation.cover_cases", return_value=covered),
        ):
            result = generate(self.sample, "symbolic", seed=0, limit=10)
        self.assertEqual([case.args["score"] for case in result.cases], [0, 62])
        self.assertEqual(
            [(item.tool, item.status) for item in result.diagnostics],
            [("check", "timeout"), ("cover", "ok")],
        )

    def test_an_unexpected_check_timeout_exception_does_not_discard_cover(self):
        covered = ToolCandidates(
            [make(0, "cover")],
            [Diagnostic("cover", "ok", "cover still ran")],
        )
        with (
            patch(
                "contractlab.generation.check_cases",
                side_effect=TimeoutError("hard deadline"),
            ),
            patch("contractlab.generation.cover_cases", return_value=covered),
        ):
            result = generate(self.sample, "symbolic", seed=0, limit=10)
        self.assertEqual([case.args["score"] for case in result.cases], [0])
        self.assertEqual(result.diagnostics[0].tool, "check")
        self.assertEqual(result.diagnostics[0].status, "timeout")
        self.assertIn("TimeoutError: hard deadline", result.diagnostics[0].message)
        self.assertEqual(result.diagnostics[1].status, "ok")

    def test_merge_rejects_non_positive_budget(self):
        for limit in (0, -1, True):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                merge_cases(self.sample, [], [], limit)


if __name__ == "__main__":
    unittest.main()
