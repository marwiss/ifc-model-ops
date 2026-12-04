# SPDX-License-Identifier: AGPL-3.0-or-later
"""The core against the catalogue: the same operations, limits and value lists, and the catalogue's examples applied by the core.

The first tests need the standard library alone. Those that apply operations need IfcOpenShell and are skipped without it:

    python -I -m unittest discover -s tests
"""

import importlib.util
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import ifc_model_ops as core  # noqa: E402

with open(os.path.join(ROOT, "model-ops.json"), encoding="utf-8") as fh:
    CATALOGUE = json.load(fh)
HAS_IFCOPENSHELL = importlib.util.find_spec("ifcopenshell") is not None
CS = core._ChangeSet

# The limits the core holds with a constant of its own, by the catalogue's name.
CONSTANTS = {"max_ids": CS.MAX_IDS, "max_rooms": CS.MAX_ROOMS, "max_outline": CS.MAX_OUTLINE, "max_depth": CS.MAX_DEPTH,
             "curtain_max_height": CS.MAX_DEPTH, "max_layers_thickness": CS.MAX_LAYERS_THICKNESS, "min_wall_length": CS.MIN_WALL,
             "max_layers": CS.MAX_LAYERS, "max_risers": CS.MAX_RISERS, "curtain_max_bays": CS.MAX_BAYS,
             "curtain_max_rows": CS.MAX_ROWS, "curtain_max_panels": CS.MAX_PANELS}
# The value lists the core keeps, by the catalogue's name.
VALUE_LISTS = {"roof_shapes": list(CS.ROOF_TYPES), "material_categories": list(CS.MATERIAL_CATEGORIES),
               "layer_roles": list(CS.LAYER_ROLES), "statuses": list(CS.STATUSES), "door_operations": list(CS.DOOR_OPERATIONS),
               "window_partitions": list(CS.WINDOW_PARTITIONS), "element_classes": list(CS.ELEMENT_CLASSES)}


class CatalogueTest(unittest.TestCase):
    def test_form_and_operations(self):
        self.assertEqual(core.FORM, CATALOGUE["form"])
        names = [op["name"] for op in CATALOGUE["operations"]]
        methods = sorted(m[3:] for m in dir(CS) if m.startswith("op_"))
        self.assertEqual(sorted(names), methods, "one method op_<name> per operation of the catalogue, and no other")
        created = [op["name"] for op in CATALOGUE["operations"] if op["ref"] != "none"]
        self.assertEqual(sorted(created), sorted(CS.CREATES), "the operations that give a ref")

    def test_limits(self):
        for name, value in CONSTANTS.items():
            limit = CATALOGUE["limits"][name]
            self.assertEqual(limit["value"], value, name)
            self.assertIn(limit["applies"], ("core", "both"), name + ": the core checks it, so the catalogue says so")

    def test_value_lists(self):
        for name, values in VALUE_LISTS.items():
            self.assertEqual(CATALOGUE["enums"][name]["values"], values, name)
        kinds = sorted(set(CS.TYPE_KINDS) | set(CS.ELEMENT_TYPE_KINDS) | {"door", "window", "curtain_wall"})
        self.assertEqual(sorted(CATALOGUE["enums"]["type_kinds"]["values"]), kinds, "type_kinds")

    def test_public_names(self):
        self.assertIs(core.ChangeSet, core._ChangeSet)
        self.assertIs(core.topology, core._ifc_topology)
        self.assertIs(core.DataspatiumError, core.ModelOpsError)
        self.assertFalse(hasattr(CS, "proposal"), "the change proposal is the host's")


def base_model(schema="IFC4X3_ADD2"):
    """A new model as a client makes one: metres, the Model context with Body and Axis, a site and a building, no storey."""
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.context
    import ifcopenshell.api.project
    import ifcopenshell.api.root
    import ifcopenshell.api.unit

    model = ifcopenshell.api.project.create_file(version=schema)
    project = ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="Project")
    units = [ifcopenshell.api.unit.add_si_unit(model, unit_type=kind) for kind in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT", "PLANEANGLEUNIT")]
    ifcopenshell.api.unit.assign_unit(model, units=units)
    context = ifcopenshell.api.context.add_context(model, context_type="Model")
    ifcopenshell.api.context.add_context(model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=context)
    ifcopenshell.api.context.add_context(model, context_type="Model", context_identifier="Axis", target_view="GRAPH_VIEW", parent=context)
    site = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSite", name="Site")
    ifcopenshell.api.aggregate.assign_object(model, products=[site], relating_object=project)
    building = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuilding", name="Building")
    ifcopenshell.api.aggregate.assign_object(model, products=[building], relating_object=site)
    return model


def examples():
    """The catalogue's examples in its order, without those a new model cannot take: the ones that name an element by a GlobalId
    or a STEP id of another model, and the rooms, which need walls that close (test_spaces). No later example names a room."""
    out = []
    for op in CATALOGUE["operations"]:
        for ex in op["examples"]:
            o = ex["operation"]
            named = [o.get("id")] + list(o.get("ids") or []) + [o.get("wall_id")]
            if o["tool"] == "create_spaces" or any(n is not None and not str(n).startswith("new-") for n in named):
                continue
            out.append(o)
    return out


@unittest.skipUnless(HAS_IFCOPENSHELL, "IfcOpenShell is not installed")
class CoreTest(unittest.TestCase):
    def test_examples(self):
        """The catalogue's examples, one change set in its order, make a model without schema errors."""
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(examples())
        self.assertTrue(cs.created, "elements made")
        findings, errors = cs.findings()
        self.assertEqual(errors, 0, findings[:5])
        self.assertEqual(len(model.by_type("IfcBuildingStorey")), 2)
        self.assertEqual(len(model.by_type("IfcWall")), 2)
        self.assertEqual(len(model.by_type("IfcRailing")), 0, "the railing deleted")

    def test_spaces(self):
        """The first example of create_spaces on a storey of two rooms: the room at a point and the one by its index."""
        model = base_model()
        corners = [[0, 0], [12, 0], [12, 10], [0, 10], [0, 0]]
        ops = [{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None}]
        ops += [{"tool": "create_wall", "storey": "Plan 1", "start": a, "end": b, "thickness": 0.2, "height": 3} for a, b in zip(corners, corners[1:])]
        ops.append({"tool": "create_wall", "storey": "Plan 1", "start": [6, 0], "end": [6, 10], "thickness": 0.1, "height": 3})
        spaces = next(op for op in CATALOGUE["operations"] if op["name"] == "create_spaces")["examples"][0]["operation"]
        cs = core.ChangeSet(model)
        cs.apply(ops + [spaces])
        rooms = sorted(s.Name for s in model.by_type("IfcSpace"))
        self.assertEqual(len(rooms), 2, rooms)
        self.assertEqual(cs.findings()[1], 0)

    def test_limits_without_the_validator(self):
        """What only the validator refused before, the core refuses too, with the step and the tool."""
        wall = {"tool": "create_wall", "storey": "Plan 1", "start": [0, 0], "end": [4, 0], "thickness": 0.2, "height": 3}
        storey = {"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None}
        cases = {
            "at least 0.01 m apart": [dict(wall, end=[0.005, 0])],
            "whole numbers": [{"tool": "create_storeys_and_grid", "storeys": [], "grid": {"x_spacing": 6, "x_count": 2.5, "y_spacing": 5, "y_count": 1}}],
            "nothing would move": [wall, {"tool": "transform_elements", "ids": ["new-1"], "dx": 0, "dy": 0, "dz": 0}],
            "at most 500 ids": [{"tool": "delete_elements", "ids": list(range(1, 502)), "confirm": True}],
            "more than 5 m": [{"tool": "define_type", "kind": "wall", "name": "T", "predefined_type": None,
                               "layers": [{"material": "Concrete", "thickness": 3, "category": None, "role": None},
                                          {"material": "Concrete", "thickness": 2.5, "category": None, "role": None}]}],
        }
        for words, ops in cases.items():
            with self.subTest(words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    core.ChangeSet(base_model()).apply([storey] + ops)
                self.assertIn(words, str(caught.exception))
                self.assertRegex(str(caught.exception), r"^step \d+ \(\w+\): ")

    def test_topology(self):
        """An open box: two walls with an open end, by GlobalId, and none it could not read."""
        model = base_model()
        corners = [[0, 0], [12, 0], [12, 8], [0, 8]]
        ops = [{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None}]
        ops += [{"tool": "create_wall", "storey": "Plan 1", "start": a, "end": b, "thickness": 0.2, "height": 3} for a, b in zip(corners, corners[1:])]
        cs = core.ChangeSet(model)
        cs.apply(ops)
        [storey] = core.topology(model)
        self.assertEqual(len(storey["dangling"]), 2)
        self.assertTrue(all(len(g) == 22 for g in storey["dangling"]))
        self.assertEqual(storey["unread_walls"], [])
        self.assertFalse(storey["closed"])


if __name__ == "__main__":
    unittest.main()
