# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests of tools/check_catalogue.py: the real catalogue is clean, and broken copies of it are not.

Run from the repository's root: python -I -m unittest discover -s tests
"""

import copy
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("check_catalogue", ROOT / "tools" / "check_catalogue.py")
check_catalogue = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_catalogue)


class CatalogueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogue = check_catalogue.load(ROOT / "model-ops.json")

    def op(self, catalogue, name):
        return next(o for o in catalogue["operations"] if o["name"] == name)

    def test_real_catalogue_is_clean(self):
        self.assertEqual(check_catalogue.check(self.catalogue), [])

    def test_twenty_eight_operations_each_with_an_example(self):
        ops = self.catalogue["operations"]
        self.assertEqual(len(ops), 28)
        self.assertTrue(all(o["examples"] for o in ops))

    def test_missing_required_key(self):
        broken = copy.deepcopy(self.catalogue)
        del self.op(broken, "create_wall")["summary"]
        problems = check_catalogue.check(broken)
        self.assertTrue(any("create_wall" in p or "operations[2]" in p for p in problems), problems)
        self.assertTrue(any("missing summary" in p for p in problems), problems)

    def test_example_that_breaks_its_schema(self):
        broken = copy.deepcopy(self.catalogue)
        example = self.op(broken, "create_wall")["examples"][0]["operation"]
        example["height"] = -1  # a wall's height is more than 0
        del example["start"]  # and start is required
        problems = check_catalogue.check(broken)
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(all("operation create_wall: examples[0].operation" in p for p in problems), problems)

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as printed:
            good, bad = Path(folder) / "good.json", Path(folder) / "bad.json"
            good.write_text(json.dumps(self.catalogue), encoding="utf-8")
            broken = copy.deepcopy(self.catalogue)
            self.op(broken, "delete_elements")["examples"][0]["operation"]["confirm"] = False
            bad.write_text(json.dumps(broken), encoding="utf-8")
            self.assertEqual(check_catalogue.main([str(good)]), 0)
            self.assertEqual(check_catalogue.main([str(bad)]), 1)
        self.assertIn("delete_elements", printed.getvalue())


class ValidatorTest(unittest.TestCase):
    def test_integer_and_boolean(self):
        schema = {"type": "integer", "minimum": 1}
        self.assertEqual(check_catalogue.validate(schema, 2.0), [])
        self.assertTrue(check_catalogue.validate(schema, True))
        self.assertTrue(check_catalogue.validate(schema, 0))

    def test_pattern_dollar_is_the_end(self):
        schema = {"type": "string", "pattern": "^new-[1-9][0-9]*$"}
        self.assertEqual(check_catalogue.validate(schema, "new-12"), [])
        self.assertTrue(check_catalogue.validate(schema, "new-12\n"))

    def test_const_true_is_not_one(self):
        self.assertTrue(check_catalogue.validate({"const": True}, 1))

    def test_unsupported_keyword(self):
        problems = check_catalogue.check_schema({"type": "string", "minLength": 1}, "x", {})
        self.assertEqual(problems, ["x: unsupported keyword minLength"])



class PackageTest(unittest.TestCase):
    """The package (1.7.1): the module reads its catalogue, and pyproject.toml installs both under the names the module looks for."""

    def test_catalogue_beside_the_module(self):
        spec = importlib.util.spec_from_file_location("ifc_model_ops_for_test", ROOT / "ifc_model_ops.py")
        core = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(core)
        got = core.catalogue()
        self.assertEqual(got, json.loads((ROOT / "model-ops.json").read_text(encoding="utf-8")))
        self.assertIn("catalogue", core.__all__)
        with tempfile.TemporaryDirectory() as tmp:
            lone = Path(tmp) / "ifc_model_ops.py"
            lone.write_text((ROOT / "ifc_model_ops.py").read_text(encoding="utf-8"), encoding="utf-8")
            spec = importlib.util.spec_from_file_location("ifc_model_ops_lone", lone)
            alone = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(alone)
            with self.assertRaises(FileNotFoundError):
                alone.catalogue()
            (Path(tmp) / "ifc_model_ops.json").write_text(json.dumps({"catalogue": "x"}), encoding="utf-8")
            self.assertEqual(alone.catalogue(), {"catalogue": "x"}, "the installed name first")

    def test_pyproject(self):
        import tomllib
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        meta = project["project"]
        self.assertEqual([meta["name"], meta["license"], meta["requires-python"], meta["dynamic"], meta.get("dependencies", [])],
                         ["ifc-model-ops", "AGPL-3.0-or-later", ">=3.11", ["version"], []])
        self.assertEqual(set(meta["license-files"]), {"LICENSE", "NOTICE"})
        hatch = project["tool"]["hatch"]
        self.assertEqual(hatch["version"]["path"], "ifc_model_ops.py")
        self.assertEqual(hatch["build"]["targets"]["wheel"]["only-include"], ["ifc_model_ops.py"])
        self.assertEqual(hatch["build"]["targets"]["wheel"]["force-include"], {"model-ops.json": "ifc_model_ops.json"})


if __name__ == "__main__":
    unittest.main()
