# SPDX-License-Identifier: AGPL-3.0-or-later
"""The conformance cases (conformance/*.json): their form against the catalogue, and, with IfcOpenShell, the facts the core gives
for their steps. The comparison itself is tried on facts made different on purpose.

    python -I -m unittest discover -s tests
"""

import copy
import importlib.util
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("conformance", os.path.join(ROOT, "tools", "conformance.py"))
conformance = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(conformance)
HAS_IFCOPENSHELL = importlib.util.find_spec("ifcopenshell") is not None


class FormTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker, cls.catalogue = conformance.catalogue()
        cls.cases = conformance.cases()

    def test_cases_hold_their_form(self):
        self.assertTrue(self.cases, "at least the reference house")
        for name, case in self.cases:
            with self.subTest(name):
                self.assertEqual(conformance.check(case, self.checker, self.catalogue), [])
                self.assertTrue(case["facts"].get("counts"), "the facts are written")

    def test_reference_house(self):
        case = dict(self.cases)["provhuset.json"]
        tools = {step["tool"] for step in case["steps"]}
        for tool in ("create_storeys_and_grid", "define_type", "create_wall", "create_slab", "create_roof", "create_opening",
                     "create_spaces", "set_classification", "set_properties", "set_site"):
            self.assertIn(tool, tools)
        counts = case["facts"]["counts"]
        self.assertEqual((counts["IfcBuildingStorey"], counts["IfcWall"], counts["IfcSpace"], counts["IfcDoor"], counts["IfcWindow"]),
                         (2, 10, 4, 3, 8))
        self.assertEqual(case["facts"]["georeferencing"][0]["crs"], "EPSG:5845")

    def test_a_ref_named_before_it_is_given(self):
        case = copy.deepcopy(dict(self.cases)["provhuset.json"])
        wall = next(i for i, s in enumerate(case["steps"]) if s["tool"] == "create_wall")
        case["steps"][wall]["type"] = "new-99"
        self.assertTrue(any("names new-99 before" in p for p in conformance.check(case, self.checker, self.catalogue)))

    def test_a_step_against_its_schema(self):
        case = copy.deepcopy(dict(self.cases)["provhuset.json"])
        case["steps"][0]["grid"]["x_count"] = "two"
        self.assertTrue(any(p.startswith("step 1 (create_storeys_and_grid)") for p in conformance.check(case, self.checker, self.catalogue)))

    def test_compare(self):
        facts = {"a": [1.0, {"b": "x"}], "n": 2.0004}
        self.assertEqual(conformance.compare(facts, {"a": [1.001, {"b": "x"}], "n": 2.0}), [], "within the tolerance")
        self.assertEqual(conformance.compare(facts, {"a": [1.0, {"b": "y"}], "n": 2.0004}), ['facts.a[1].b: "x", got "y"'])
        self.assertEqual(conformance.compare(facts, {"a": [1.0], "n": 2.0004}), ["facts.a: 2 items, got 1"])
        self.assertEqual(conformance.compare({"t": True}, {"t": 1}), ["facts.t: true, got 1"], "a boolean is not a number")


@unittest.skipUnless(HAS_IFCOPENSHELL, "IfcOpenShell is not installed")
class ApplyTest(unittest.TestCase):
    def test_cases_give_their_facts(self):
        for name, case in conformance.cases():
            with self.subTest(name):
                self.assertEqual(conformance.compare(case["facts"], conformance.apply(case)), [])

    def test_new_model(self):
        sys.path.insert(0, ROOT)
        import ifc_model_ops as core
        model = core.new_model()
        facts = core.facts(model)
        self.assertEqual(facts["schema"], "IFC4X3_ADD2")
        self.assertEqual((facts["counts"]["IfcSite"], facts["counts"]["IfcBuilding"]), (1, 1))
        self.assertEqual(facts["storeys"], [])
        self.assertEqual(len(model.by_type("IfcGeometricRepresentationSubContext")), 2, "Body and Axis")
        with self.assertRaises(core.ModelOpsError):
            core.new_model("IFC2X3")


if __name__ == "__main__":
    unittest.main()
