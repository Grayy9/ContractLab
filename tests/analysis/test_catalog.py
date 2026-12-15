import unittest
from dataclasses import replace
from pkgutil import ModuleInfo
from types import SimpleNamespace
from unittest.mock import Mock, patch

from samples import catalog, grade


class CatalogTests(unittest.TestCase):
    def setUp(self):
        modules = [ModuleInfo(None, f"samples.{name}", False) for name in ("first", "bad", "last")]
        self.enterContext(patch("samples.iter_modules", return_value=modules))
        self.load = self.enterContext(patch("samples.import_module"))
        self.buggy, self.fixed = grade.SAMPLES
        self.first = SimpleNamespace(SAMPLES=(self.buggy,))
        self.last = SimpleNamespace(SAMPLES=(self.fixed,))
        self.expected = {("grade", "buggy"): self.buggy, ("grade", "fixed"): self.fixed}

    def test_import_failure_is_reported_and_later_modules_are_registered(self):
        error = RuntimeError("failed during import")
        self.load.side_effect = [self.first, error, self.last]
        handler = Mock()
        self.assertEqual(catalog(on_error=handler), self.expected)
        handler.assert_called_once_with("samples.bad", error)

    def test_invalid_module_does_not_register_even_its_valid_entries(self):
        pending = replace(self.buggy, sample_id="partial")
        invalid = replace(self.fixed, manual_cases=({"score": 101},))
        for bad_entry in (invalid, self.buggy, pending):
            with self.subTest(entry=bad_entry):
                bad = SimpleNamespace(SAMPLES=(pending, bad_entry))
                self.load.side_effect = [self.first, bad, self.last]
                handler = Mock()
                self.assertEqual(catalog(on_error=handler), self.expected)
                handler.assert_called_once()
                name, error = handler.call_args.args
                self.assertEqual(name, "samples.bad")
                self.assertIsInstance(error, ValueError)

    def test_default_catalog_raises_on_import_duplicate_and_invalid_case(self):
        invalid = replace(self.fixed, manual_cases=({"score": 101},))
        for bad, error_type, message in (
            (RuntimeError("import failed"), RuntimeError, "import failed"),
            (self.first, ValueError, "Duplicate sample"),
            (SimpleNamespace(SAMPLES=(invalid,)), ValueError, "outside domain"),
        ):
            with self.subTest(message=message):
                self.load.side_effect = [self.first, bad, self.last]
                with self.assertRaisesRegex(error_type, message):
                    catalog()
