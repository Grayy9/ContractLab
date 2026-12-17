import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from importlib import import_module
from pathlib import Path
from pkgutil import ModuleInfo
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from contractlab.analysis import analyze
from contractlab.cli import main
from contractlab.models import Case, CaseResult, Coverage, Diagnostic, ExecutionResult, GenerationResult
from samples import catalog


ROOT = Path(__file__).resolve().parents[2]


class AppTests(unittest.TestCase):
    def setUp(self):
        rows = json.loads((ROOT / "tests/fixtures/grade.json").read_text(encoding="utf-8"))
        cases = [Case(**{**row, "sources": tuple(row["sources"])}) for row in rows[:2]]
        self.generation, self.execution, self.reporting = Mock(), Mock(), Mock()
        self.generation.generate.return_value = GenerationResult(cases)
        self.execution.replay.side_effect = self.replay
        self.enterContext(patch.dict(sys.modules, {
            "contractlab.generation": self.generation,
            "contractlab.execution": self.execution,
            "contractlab.reporting": self.reporting,
        }))
        self.app = AppTest.from_file(ROOT / "app.py", default_timeout=15).run()
        self.assertFalse(self.app.exception)

    @staticmethod
    def replay(sample, cases):
        rows = [CaseResult(case, value, value, "pass")
                for case, value in zip(cases, (False, True), strict=True)]
        line = 11 if sample.variant == "buggy" else 19
        return ExecutionResult(rows, Coverage([line, line + 1, line + 2], [],
                                              [(line, line + 1), (line, line + 2)], []))

    def test_cli_and_app_produce_matching_reports(self):
        app = self.app
        app.number_input(key="limit").set_value(2).run()
        app.button(key="run").click().run()
        self.assertFalse(app.exception)
        ui_report = self.reporting.render_report.call_args.args[0]
        dot = app.get("graphviz_chart")[0].proto.spec
        self.assertRegex(dot, r'11 -> 12 .*#07825F')
        self.assertTrue(any("2/2 条" in caption.value for caption in app.caption))
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--sample", "grade", "--limit", "2", "--output", directory]), 0)
            cli_report, output = self.reporting.export_report.call_args.args
            self.assertEqual(output.name, cli_report.run_id)
            self.assertTrue(output.is_dir())
        self.assertNotEqual(ui_report.run_id, cli_report.run_id)
        for field in ("sample", "strategy", "limit", "seed", "analysis", "generation", "execution"):
            self.assertEqual(getattr(ui_report, field), getattr(cli_report, field))

    def test_switching_versions_reuses_pair_and_changing_settings_hides_old_result(self):
        app = self.app
        app.button(key="pair").click().run()
        self.assertIn("if score > 60", app.code[0].value)
        app.segmented_control(key="variant").set_value("fixed").run()
        self.assertIn("if score >= 60", app.code[0].value)
        self.assertEqual(self.reporting.render_report.call_args.args[0].sample.variant, "fixed")
        self.generation.generate.assert_called_once()
        self.assertEqual(self.execution.replay.call_count, 2)
        app.radio(key="strategy").set_value("random").run()
        app.number_input(key="seed").set_value(7).run()
        self.assertEqual(self.reporting.render_report.call_count, 2)
        self.assertFalse(app.exception)

    def test_single_run_supersedes_old_pair_when_switching_versions(self):
        app = self.app
        app.button(key="pair").click().run()
        app.button(key="run").click().run()
        self.assertEqual(app.button(key="export").label, "导出记录")
        app.segmented_control(key="variant").set_value("fixed").run()
        self.assertFalse(app.exception)
        self.assertEqual(self.reporting.render_report.call_count, 2)
        self.assertNotIn("#07825F", app.get("graphviz_chart")[0].proto.spec)

    def test_import_failure_allows_switching_between_healthy_samples(self):
        modules = [ModuleInfo(None, f"samples.{name}", False) for name in ("bad", "temperature", "grade")]

        def load(name):
            if name == "samples.bad":
                raise RuntimeError("sample import failed")
            return import_module(name)

        with patch("samples.iter_modules", return_value=modules), patch("samples.import_module", side_effect=load):
            app = AppTest.from_file(ROOT / "app.py", default_timeout=15).run()
            self.assertIn("samples.bad", app.sidebar.warning[0].value)
            self.assertIn("is_pass", app.code[0].value)
            app.selectbox(key="sample").select("temperature").run()
            self.assertIn("is_comfortable", app.code[0].value)
            self.assertFalse(app.exception)

    def test_graphviz_preview_is_valid_dot_before_and_after_switching(self):
        app = self.app
        static_dot = app.get("graphviz_chart")[0].proto.spec
        self.assertIn('11 -> 12', static_dot)
        app.button(key="pair").click().run()
        app.segmented_control(key="variant").set_value("fixed").run()
        fixed_dot = app.get("graphviz_chart")[0].proto.spec
        self.assertRegex(fixed_dot, r'19 -> 20 .*#07825F')
        self.assertNotIn('11 -> 12', fixed_dot)

    def test_measured_grade_steps_preserve_coverage_and_expose_boundary(self):
        app = self.app
        for count, lines, branches in ((1, "2/3", "1/2"), (2, "3/3", "2/2"), (3, "3/3", "2/2")):
            app.segmented_control(key="preview").set_value(count).run()
            self.assertFalse(app.exception)
            self.assertTrue(any(f"{lines} 行" in item.value and f"{branches} 条" in item.value
                                for item in app.caption))
            dot = app.get("graphviz_chart")[0].proto.spec
            self.assertEqual("style=dashed" in dot, count == 1)
            self.assertEqual(bool(app.success), count < 3)
        self.assertIn("60 分违反后置条件", app.warning[0].value)
        app.segmented_control(key="variant").set_value("fixed").run()
        self.assertEqual(app.segmented_control(key="preview").value, 3)
        self.assertIn("60 分通过", app.success[0].value)
        self.assertIn("`True`", app.success[0].value)
        self.assertRegex(app.get("graphviz_chart")[0].proto.spec, r'19 -> 20 .*#07825F')
        self.generation.generate.assert_not_called()
        self.execution.replay.assert_not_called()
        self.reporting.render_report.assert_not_called()

    def test_run_takes_priority_and_can_be_hidden_to_reopen_preview(self):
        app = self.app
        app.segmented_control(key="preview").set_value(1).run()
        app.button(key="pair").click().run()
        self.assertTrue(any("2/2 条" in item.value for item in app.caption))
        self.assertFalse(app.success)
        app.toggle[0].set_value(False).run()
        app.segmented_control(key="preview").set_value(1).run()
        self.assertTrue(any("1/2 条" in item.value for item in app.caption))
        app.toggle[0].set_value(True).run()
        self.assertTrue(any("2/2 条" in item.value for item in app.caption))
        self.generation.generate.assert_called_once()

    def test_moved_or_changed_source_disables_stale_preview(self):
        info = analyze(catalog()["grade", "buggy"])
        moved = replace(info, start_line=info.start_line + 2, end_line=info.end_line + 2)
        edited = replace(info, source=info.source.replace("score > 60", "score > 61"))
        for changed in (moved, edited):
            with self.subTest(changed=changed), patch("contractlab.analysis.analyze", return_value=changed):
                self.app.run()
                self.assertIn("重新采集", self.app.warning[0].value)
                self.assertNotIn("#07825F", self.app.get("graphviz_chart")[0].proto.spec)
                self.assertFalse(self.app.exception)

    def test_empty_symbolic_run_shows_tool_diagnostic_without_coverage(self):
        self.generation.generate.return_value = GenerationResult([], [Diagnostic("cover", "timeout", "deadline")])
        app = self.app
        app.radio(key="strategy").set_value("symbolic").run()
        app.button(key="run").click().run()
        self.assertFalse(app.exception)
        self.assertIn("用例生成失败", app.error[0].value)
        self.assertIn("deadline", app.text[0].value)
        self.assertNotIn("#07825F", app.get("graphviz_chart")[0].proto.spec)

    def test_failed_generation_does_not_block_another_sample(self):
        app = self.app
        self.generation.generate.side_effect = TimeoutError("example timeout")
        app.button(key="run").click().run()
        self.assertIn("example timeout", app.error[0].value)
        self.reporting.render_report.assert_not_called()
        app.selectbox(key="sample").select("temperature").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertIn("is_comfortable", app.code[0].value)
