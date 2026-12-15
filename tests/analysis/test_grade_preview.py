"""Refresh the measured preview with python -m tests.analysis.test_grade_preview."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from pkgutil import resolve_name

import coverage
import icontract

from contractlab.analysis import analyze
from samples import catalog, grade


FIXTURE = Path(__file__).parents[1] / "fixtures" / "grade_preview.json"


def _capture_step(target, scores):
    """Measure a fresh prefix and keep the result of its last input."""
    cases = [(score, grade.expected(score)) for score in scores]
    measured = coverage.Coverage(
        branch=True, data_file=None, config_file=False, include=[grade.__file__]
    )
    with measured.collect():
        for score, expected in cases:
            try:
                actual = target(score)
            except icontract.ViolationError:
                actual = None
                verdict = "violation"
            else:
                verdict = "pass" if actual is expected else "fail"
    with tempfile.TemporaryDirectory() as directory:
        json_path = Path(directory) / "coverage.json"
        measured.json_report(morfs=[grade], outfile=str(json_path))
        files = json.loads(json_path.read_text(encoding="utf-8"))["files"]
    (source_file,) = files.values()
    function = source_file["functions"][target.__name__]
    return {
        "score": scores[-1],
        "expected": expected,
        "actual": actual,
        "verdict": verdict,
        "coverage": {
            "executed_lines": function["executed_lines"],
            "missing_lines": function["missing_lines"],
            "executed_branches": function["executed_branches"],
            "missing_branches": function["missing_branches"],
        },
    }


def _build_snapshot():
    rows = json.loads(FIXTURE.with_name("grade.json").read_text(encoding="utf-8"))
    scores = [row["args"]["score"] for row in rows]
    samples = catalog()
    snapshots = {}
    for variant in ("buggy", "fixed"):
        sample = samples["grade", variant]
        target = resolve_name(sample.target)
        info = analyze(sample)
        snapshots[variant] = {
            "start_line": info.start_line,
            "source_sha256": hashlib.sha256(info.source.encode("utf-8")).hexdigest(),
            "steps": [_capture_step(target, scores[:n]) for n in range(1, len(scores) + 1)],
        }
    return snapshots


class GradePreviewTests(unittest.TestCase):
    def test_snapshot_matches_fresh_coverage_and_real_contract_results(self):
        snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(snapshot, _build_snapshot())

        for variant in ("buggy", "fixed"):
            with self.subTest(variant=variant):
                steps = snapshot[variant]["steps"]
                self.assertEqual([step["score"] for step in steps], [50, 80, 60])
                self.assertEqual([step["expected"] for step in steps], [False, True, True])
                self.assertIs(steps[-1]["actual"], None if variant == "buggy" else True)
                self.assertEqual(
                    [step["verdict"] for step in steps],
                    ["pass", "pass", "violation" if variant == "buggy" else "pass"],
                )


if __name__ == "__main__":
    FIXTURE.write_text(json.dumps(_build_snapshot(), indent=2) + "\n", encoding="utf-8")
