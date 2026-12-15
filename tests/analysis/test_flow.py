import tempfile
import unittest
from pathlib import Path

from contractlab.analysis import SourceAnalysisError, analyze, analyze_path, control_flow, dot_source
from contractlab.models import Branch, Coverage
from samples import catalog


def parse_example(source):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "example.py"
        path.write_text(source, encoding="utf-8")
        return analyze_path(path, "example")


class FlowTests(unittest.TestCase):
    def test_grade_targets_and_returns_use_original_lines(self):
        for version, op in (("buggy", ">"), ("fixed", ">=")):
            info = analyze(catalog()["grade", version])
            line = info.start_line
            self.assertEqual(info.branches, (Branch(line + 1, f"score {op} 60", line + 2, line + 3),))
            flow = control_flow(info)
            self.assertEqual(flow.branches, info.branches)
            self.assertEqual(flow.links, {line: line + 1, line + 2: -line, line + 3: -line})

    def test_nested_if_elif_else_and_outer_continuation(self):
        info = parse_example('''\
def example(x, y):
    """A docstring is not a branch target."""
    if x < 0:
        if y:
            return -1
    elif x == 0:
        return 0
    else:
        x += y
    return x
''')
        self.assertEqual(info.branches, (
            Branch(3, "x < 0", 4, 6),
            Branch(4, "y", 5, 10),
            Branch(6, "x == 0", 7, 9),
        ))
        self.assertEqual(control_flow(info).links, {1: 3, 5: -1, 7: -1, 9: 10, 10: -1})

    def test_early_returns_do_not_link_to_unreachable_statements(self):
        info = parse_example('''\
def example(x):
    if x:
        return 1
    else:
        return 0
    if x > 2:
        return 2
''')
        self.assertEqual(info.branches, (Branch(2, "x", 3, 5),))
        self.assertEqual(control_flow(info).links, {1: 2, 3: -1, 5: -1})

    def test_no_else_at_end_uses_function_exit(self):
        info = parse_example("def example(x):\n    if x:\n        return 42\n")
        self.assertEqual(info.branches, (Branch(2, "x", 3, -1),))

    def test_bare_annotation_is_not_a_coverage_target(self):
        info = parse_example('''\
def example(x):
    if x:
        result: int
        return 1
    return 0
''')
        self.assertEqual(info.branches, (Branch(2, "x", 4, 5),))
        flow = control_flow(info)
        self.assertNotIn(3, flow.links)
        self.assertEqual(flow.links, {1: 2, 4: -1, 5: -1})

    def test_unsupported_flow_reports_line_instead_of_drawing_false_arcs(self):
        for statement in ("while x:\n        x -= 1", "if x: return 1"):
            with self.subTest(statement=statement), self.assertRaisesRegex(SourceAnalysisError, "第 2 行"):
                parse_example(f"def example(x):\n    {statement}\n    return 0\n")

    def test_dot_highlights_only_measured_arcs_and_lists_unmapped_arcs(self):
        info = analyze(catalog()["grade", "buggy"])
        dot, unmapped = dot_source(info, Coverage([], [], [(11, 13)], [(11, 12), (999, 1000)]))
        self.assertRegex(dot, r'11 -> 13 .*#07825F')
        self.assertRegex(dot, r'11 -> 12 .*style=dashed')
        self.assertEqual(unmapped, [(999, 1000)])
        static, _ = dot_source(info)
        self.assertNotIn("#07825F", static)
        conflict, pending = dot_source(info, Coverage([], [], [(11, 13)], [(11, 13)]))
        self.assertEqual(pending, [(11, 13)])
        self.assertEqual(static, conflict)

    def test_fixed_version_uses_its_own_real_lines(self):
        info = analyze(catalog()["grade", "fixed"])
        dot, unmapped = dot_source(info, Coverage([], [], [(19, 20), (19, 21)], []))
        self.assertRegex(dot, r'19 -> 20 .*#07825F')
        self.assertRegex(dot, r'19 -> 21 .*#07825F')
        self.assertFalse(unmapped)
