import json
import unittest
from pathlib import Path

from contractlab.execution import format_coverage, replay
from contractlab.execution.coverage import extract_function_coverage
from contractlab.models import Case, Coverage, Sample
from samples import catalog, grade


def _branchless_target(x: int) -> int:
    return x + 1


def _branchless_oracle(x: int) -> int:
    return x + 1


def _empty_body_target(x: int) -> int:
    """无可执行语句的函数。"""


def _empty_body_oracle(x: int) -> int:
    return x


def _helper_in_same_file(x: int) -> int:
    if x > 0:
        return x * 2
    return -x


def _target_with_same_file_oracle(x: int) -> int:
    if x >= 0:
        return x
    return -x


def _oracle_in_same_file(x: int) -> int:
    # 故意走额外分支，验证 oracle 的执行不会污染目标函数覆盖率。
    if x == 999:
        return 999
    if x >= 0:
        return x
    return -x


class CoverageTests(unittest.TestCase):
    def setUp(self):
        samples = catalog()
        self.buggy = samples["grade", "buggy"]
        self.fixed = samples["grade", "fixed"]

    def _grade_cases(self, variant: str, scores: list[int]) -> list[Case]:
        return [
            Case("grade", variant, {"score": score}, ("manual",))
            for score in scores
        ]

    def test_grade_buggy_isolated_rounds_give_1_2_2_2_1_2(self):
        first = replay(self.buggy, self._grade_cases("buggy", [50]))
        second = replay(self.buggy, self._grade_cases("buggy", [50, 80]))
        third = replay(self.buggy, self._grade_cases("buggy", [50]))

        self.assertEqual(format_coverage(first.coverage), ("2/3 行", "1/2 条"))
        self.assertEqual(format_coverage(second.coverage), ("3/3 行", "2/2 条"))
        self.assertEqual(format_coverage(third.coverage), ("2/3 行", "1/2 条"))

        # 中间一轮核对原始行号与元组分支对，排除同文件其他函数。
        self.assertEqual(second.coverage.executed_lines, [11, 12, 13])
        self.assertEqual(second.coverage.missing_lines, [])
        self.assertEqual(second.coverage.executed_branches, [(11, 12), (11, 13)])
        self.assertEqual(second.coverage.missing_branches, [])
        self.assertTrue(
            all(isinstance(arc, tuple) for arc in second.coverage.executed_branches)
        )
        # 第三轮不应残留第二轮已覆盖的真分支 (11, 12)。
        self.assertEqual(third.coverage.executed_lines, [11, 13])
        self.assertEqual(third.coverage.missing_lines, [12])
        self.assertEqual(third.coverage.executed_branches, [(11, 13)])
        self.assertEqual(third.coverage.missing_branches, [(11, 12)])

    def test_grade_fixed_uses_its_own_lines_and_stays_isolated(self):
        first = replay(self.fixed, self._grade_cases("fixed", [50]))
        second = replay(self.fixed, self._grade_cases("fixed", [50, 80]))
        third = replay(self.fixed, self._grade_cases("fixed", [50]))

        self.assertEqual(format_coverage(first.coverage), ("2/3 行", "1/2 条"))
        self.assertEqual(format_coverage(second.coverage), ("3/3 行", "2/2 条"))
        self.assertEqual(format_coverage(third.coverage), ("2/3 行", "1/2 条"))
        self.assertEqual(second.coverage.executed_lines, [19, 20, 21])
        self.assertEqual(second.coverage.executed_branches, [(19, 20), (19, 21)])
        self.assertEqual(third.coverage.missing_branches, [(19, 20)])

    def test_empty_input_reports_zero_executed_and_all_missing(self):
        run = replay(self.buggy, [])
        self.assertEqual(run.results, [])
        self.assertEqual(run.coverage.executed_lines, [])
        self.assertEqual(run.coverage.missing_lines, [11, 12, 13])
        self.assertEqual(run.coverage.executed_branches, [])
        self.assertEqual(run.coverage.missing_branches, [(11, 12), (11, 13)])
        self.assertEqual(format_coverage(run.coverage), ("0/3 行", "0/2 条"))

    def test_contract_violation_still_records_executed_lines_and_branches(self):
        run = replay(self.buggy, self._grade_cases("buggy", [60]))
        self.assertEqual([r.verdict for r in run.results], ["violation"])
        self.assertEqual(run.coverage.executed_lines, [11, 13])
        self.assertEqual(run.coverage.missing_lines, [12])
        self.assertEqual(run.coverage.executed_branches, [(11, 13)])
        self.assertEqual(run.coverage.missing_branches, [(11, 12)])
        self.assertEqual(format_coverage(run.coverage), ("2/3 行", "1/2 条"))

    def test_branchless_function_formats_as_no_branches(self):
        sample = Sample(
            sample_id="branchless",
            title="无分支示例",
            variant="fixed",
            target=f"{__name__}._branchless_target",
            oracle=f"{__name__}._branchless_oracle",
            domain={"x": (0, 10)},
            manual_cases=({"x": 1},),
        )
        run = replay(sample, [Case("branchless", "fixed", {"x": 1}, ("manual",))])
        self.assertEqual(run.results[0].verdict, "pass")
        self.assertEqual(len(run.coverage.executed_lines), 1)
        self.assertEqual(run.coverage.missing_lines, [])
        self.assertEqual(run.coverage.executed_branches, [])
        self.assertEqual(run.coverage.missing_branches, [])
        self.assertEqual(format_coverage(run.coverage), ("1/1 行", "无分支"))

    def test_zero_statement_function_formats_zero_denominators(self):
        sample = Sample(
            sample_id="empty_body",
            title="空函数体示例",
            variant="fixed",
            target=f"{__name__}._empty_body_target",
            oracle=f"{__name__}._empty_body_oracle",
            domain={"x": (0, 10)},
            manual_cases=({"x": 1},),
        )
        run = replay(sample, [Case("empty_body", "fixed", {"x": 1}, ("manual",))])
        self.assertEqual(run.coverage, Coverage([], [], [], []))
        self.assertEqual(format_coverage(run.coverage), ("无可执行语句", "无分支"))

    def test_excludes_other_functions_and_oracle_in_same_file(self):
        _helper_in_same_file(5)
        _helper_in_same_file(-5)
        sample = Sample(
            sample_id="same_file",
            title="同文件隔离",
            variant="fixed",
            target=f"{__name__}._target_with_same_file_oracle",
            oracle=f"{__name__}._oracle_in_same_file",
            domain={"x": (-10, 10)},
            manual_cases=({"x": 3},),
        )
        run = replay(sample, [Case("same_file", "fixed", {"x": 3}, ("manual",))])
        self.assertEqual(run.results[0].verdict, "pass")
        # 目标函数共 3 条语句、2 条分支，仅命中非负分支。
        self.assertEqual(format_coverage(run.coverage), ("2/3 行", "1/2 条"))
        self.assertEqual(len(run.coverage.missing_lines), 1)
        self.assertEqual(len(run.coverage.executed_branches), 1)
        self.assertEqual(len(run.coverage.missing_branches), 1)

    def test_no_coverage_data_file_is_created_on_disk(self):
        data_file = Path(".coverage")
        existed = data_file.exists()
        replay(self.buggy, self._grade_cases("buggy", [50, 80]))
        self.assertEqual(data_file.exists(), existed)

    def test_extract_function_coverage_filters_and_handles_missing_entries(self):
        grade_path = Path(grade.__file__).resolve()
        rel_key = str(grade_path.relative_to(Path.cwd()))
        payload = {
            "files": {
                rel_key: {
                    "functions": {
                        "is_pass": {
                            "executed_lines": [11, 13],
                            "missing_lines": [12],
                            "executed_branches": [[11, 13]],
                            "missing_branches": [[11, 12]],
                        },
                        "is_pass_fixed": {
                            "executed_lines": [19, 20, 21],
                            "missing_lines": [],
                        },
                        "": {
                            "executed_lines": [1, 3, 5, 28],
                            "missing_lines": [],
                        },
                    }
                }
            }
        }
        cov = extract_function_coverage(payload, grade_path, "is_pass")
        self.assertEqual(cov, Coverage([11, 13], [12], [(11, 13)], [(11, 12)]))
        # 缺少 branch 字段时安全回退为空列表。
        cov_no_branch = extract_function_coverage(payload, grade_path, "is_pass_fixed")
        self.assertEqual(cov_no_branch, Coverage([19, 20, 21], [], [], []))
        with self.assertRaises(KeyError):
            extract_function_coverage(payload, Path("missing_file.py"), "is_pass")
        with self.assertRaises(KeyError):
            extract_function_coverage(payload, grade_path, "unknown_fn")


if __name__ == "__main__":
    unittest.main()
