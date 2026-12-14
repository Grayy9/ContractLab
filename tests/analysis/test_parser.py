import tempfile
import unittest
from pathlib import Path

from contractlab.analysis import SourceAnalysisError, analyze, analyze_path
from samples import catalog, grade


class ParserTests(unittest.TestCase):
    def test_contracts_use_original_file_lines(self):
        lines = Path(grade.__file__).read_text(encoding="utf-8").splitlines()
        for variant in ("buggy", "fixed"):
            info = analyze(catalog()["grade", variant])
            self.assertEqual(info.module, "samples.grade")
            self.assertEqual(info.parameters, {"score": "int"})
            self.assertEqual(info.returns, "bool")
            self.assertIn(f"def {info.name}(", lines[info.start_line - 1])
            self.assertEqual([c.kind for c in info.contracts], ["require", "ensure"])
            for contract in info.contracts:
                self.assertIn(f"@icontract.{contract.kind}", lines[contract.line - 1])
            self.assertEqual(info.source.splitlines()[-1], lines[info.end_line - 1])

    def test_invalid_file_has_syntax_location(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.py"
            path.write_text("# example\ndef broken(:\n", encoding="utf-8")
            with self.assertRaisesRegex(SourceAnalysisError, r"broken\.py:2:"):
                analyze_path(path, "broken")

    def test_file_is_parsed_without_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "example.py"
            path.write_text(
                "raise RuntimeError()\n@require(condition=lambda x: x >= 0)\n"
                "def identity(x: int):\n    return x\n", encoding="utf-8"
            )
            self.assertEqual(analyze_path(path, "identity").contracts[0].line, 2)
            with self.assertRaisesRegex(SourceAnalysisError, "missing"):
                analyze_path(path, "missing")
