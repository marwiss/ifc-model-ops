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
CONSTANTS = {"max_ids": CS.MAX_IDS, "max_parents": CS.MAX_PARENTS, "max_rooms": CS.MAX_ROOMS, "max_outline": CS.MAX_OUTLINE, "max_depth": CS.MAX_DEPTH,
             "curtain_max_height": CS.MAX_DEPTH, "max_layers_thickness": CS.MAX_LAYERS_THICKNESS, "min_wall_length": CS.MIN_WALL,
             "max_layers": CS.MAX_LAYERS, "max_risers": CS.MAX_RISERS, "max_ramp_length": CS.MAX_RAMP_LENGTH, "max_railing_height": CS.MAX_RAILING_HEIGHT, "curtain_max_bays": CS.MAX_BAYS,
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
    import ifcopenshell.api.owner.settings as owner
    import ifcopenshell.api.project

    model = ifcopenshell.api.project.create_file(version=schema)
    if schema == "IFC2X3":  # every IfcRoot has an owner history there, which names a made-up user and application
        org = model.create_entity("IfcOrganization", Name="Example")
        user = model.create_entity("IfcPersonAndOrganization", ThePerson=model.create_entity("IfcPerson", FamilyName="Example"), TheOrganization=org)
        app = model.create_entity("IfcApplication", ApplicationDeveloper=org, Version="1", ApplicationFullName="Tests", ApplicationIdentifier="tests")
        was = owner.get_user, owner.get_application
        owner.get_user, owner.get_application = (lambda f: user), (lambda f: app)
        try:
            return _base_parts(model, schema)
        finally:
            owner.get_user, owner.get_application = was
    return _base_parts(model, schema)


def _base_parts(model, schema):
    """base_model's project, units, contexts, site and building in a new file."""
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.context
    import ifcopenshell.api.root
    import ifcopenshell.api.unit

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
    or a STEP id of another model, the rooms, which need walls that close (test_spaces), and those that take a type from a library,
    which the host opens (LibraryTest). No later example names a room or a type from a library."""
    out = []
    for op in CATALOGUE["operations"]:
        for ex in op["examples"]:
            o = ex["operation"]
            named = [o.get("id")] + list(o.get("ids") or []) + [o.get("wall_id")]
            if o["tool"] == "create_spaces" or o.get("library") is not None or any(n is not None and not str(n).startswith("new-") for n in named):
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
        named = {r for o in examples() if o["tool"] == "delete_elements" for r in o["ids"]}
        gone = [c["id"] for c in cs.created if c.get("ref") in named]
        self.assertTrue(gone, "the delete example names an element the examples made")
        self.assertFalse({e.id() for e in model.by_type("IfcProduct")} & set(gone), "the element the delete example names is gone")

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


class _Profile:
    """A stand-in for an IFC profile entity: its class and attributes."""

    def __init__(self, cls, **attrs):
        self.cls, self.Position = cls, None
        self.__dict__.update(attrs)

    def is_a(self, name=None):
        parents = {"IfcRectangleHollowProfileDef": "IfcRectangleProfileDef", "IfcCircleHollowProfileDef": "IfcCircleProfileDef"}
        return self.cls if name is None else name in (self.cls, parents.get(self.cls))


class RoofTiersTest(unittest.TestCase):
    """create_roof's gambrel and mansard (1.18.0): two tiers of faces that together cover the roof's plan."""

    @staticmethod
    def area(corners):
        return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]))) / 2.0

    def test_cover(self):
        for shape, ridge, n in (("gambrel", None, 4), ("gambrel", "y", 4), ("mansard", None, 8), ("gable", None, 2)):
            faces = core._cs_roof_tiers(shape, 12.0, 8.0, 0.4, ridge, 1.2)
            self.assertEqual(len(faces), n, shape)
            self.assertAlmostEqual(sum(self.area(c) for _, c, _ in faces), 12.8 * 8.8, msg=(shape, ridge))
            self.assertEqual(sorted({t for _, _, t in faces}), [0] if shape == "gable" else [0, 1], shape)
        upper = [c for _, c, t in core._cs_roof_tiers("gambrel", 12.0, 8.0, 0.4, None, 1.2) if t == 1]
        self.assertEqual(sorted({round(y, 6) for c in upper for _, y in c}), [1.2, 4.0, 6.8], "the break 1.2 m in from both eaves, the ridge in the middle")
        mansard = [c for _, c, t in core._cs_roof_tiers("mansard", 12.0, 8.0, 0.4, None, 1.2) if t == 1]
        self.assertAlmostEqual(min(x for c in mansard for x, _ in c), 1.2)
        self.assertAlmostEqual(sum(self.area(c) for c in mansard), 9.6 * 5.6, msg="the upper hip roof covers the rectangle inside the break")


class RailingTest(unittest.TestCase):
    """create_element's railing along an edge (1.16.0): its run checked, and its posts and length."""

    def railing(self, **rl):
        return CS.element_railing(CS.__new__(CS), rl)

    def test_run(self):
        out = self.railing(path=[[0, 0], [4, 0], [4, 1.5]], height=None, rail=None, spacing=None, panel=0.01)
        self.assertEqual(out, {"path": [(0.0, 0.0), (4.0, 0.0), (4.0, 1.5)], "height": 1.1, "rail": 0.05, "spacing": 1.2, "panel": 0.01})
        for rl, words in ((dict(path=[[0, 0]]), "two to"), (dict(path=[[0, 0], [0, 0.001]]), "are the same"),
                          (dict(path=[[0, 0], [1, 0], [0, 0]]), "at least three corners"), (dict(path=[[0, 0], [1, 0]], height=3.5), "at most 3"),
                          (dict(path=[[0, 0], [1, 0]], height=0.1, rail=0.05), "less than half"),
                          (dict(path=[[0, 0], [1, 0]], spacing=0.01), "at least the rail"),
                          (dict(path=[[0, 0], [1, 0]], panel=0.06), "at most the rail"), (dict(path="0 0 1 0"), "two to")):
            with self.assertRaises(core.DataspatiumError, msg=rl) as ctx:
                self.railing(**rl)
            self.assertIn(words, str(ctx.exception))

    def test_posts(self):
        posts, length = core._cs_railing_posts([(0, 0), (2.5, 0), (2.5, 1)], 1.2)
        self.assertAlmostEqual(length, 3.5)
        # 2.5 m in three bays and 1 m in one: posts at 0, 0.833, 1.667 and 2.5 along x, then at the end, each turned along its segment.
        self.assertEqual([(round(x, 3), round(y, 3)) for x, y, _, _ in posts], [(0, 0), (0.833, 0), (1.667, 0), (2.5, 0), (2.5, 1)])
        self.assertEqual([(dx, dy) for _, _, dx, dy in posts], [(1, 0)] * 3 + [(0, 1)] * 2)
        square = [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]
        posts, length = core._cs_railing_posts(square, 1.2)
        self.assertEqual((len(posts), length), (4, 4.0), "a closed path: no second post where it began")


class SectionTest(unittest.TestCase):
    """create_element's sections (1.14.0): their sizes checked, and the areas and outlines of IFC's parameterized profiles."""

    def section(self, profile, **shape):
        return CS.element_section(CS.__new__(CS), dict(shape, profile=profile), profile)

    def test_sizes(self):
        ipe = self.section("i", x=0.15, y=0.3, wall=0.0071, flange=0.0107, fillet=0.015, section=" IPE 300 ")
        self.assertEqual(ipe, {"x": 0.15, "y": 0.3, "wall": 0.0071, "flange": 0.0107, "fillet": 0.015, "section": "IPE 300"})
        self.assertEqual(self.section("circle_hollow", radius=0.05, wall=0.004)["radius"], 0.05)
        self.assertIsNone(self.section("l", x=0.1, y=0.1, wall=0.01)["flange"])
        for profile, shape, words in (("i", dict(x=0.15, y=0.3, flange=0.01), "wall is required"),
                                      ("i", dict(x=0.15, y=0.3, wall=0.007), "flange is required"),
                                      ("i", dict(x=0.15, y=0.02, wall=0.007, flange=0.01), "too thick"),
                                      ("u", dict(x=0.05, y=0.1, wall=0.06, flange=0.008), "less than the width"),
                                      ("i", dict(x=0.15, y=0.3, wall=0.007, flange=0.01, fillet=0.08), "does not fit"),
                                      ("l", dict(x=0.1, y=0.1, wall=0.01, flange=0.01), "one thickness"),
                                      ("l", dict(x=0.1, y=0.05, wall=0.05), "both legs"),
                                      ("rectangle_hollow", dict(x=0.1, y=0.1, wall=0.05), "no hollow"),
                                      ("circle_hollow", dict(radius=0.05, wall=0.05), "less than the radius"),
                                      ("circle_hollow", dict(radius=0.05, wall=0.004, fillet=0.001), "no fillet")):
            with self.assertRaises(core.DataspatiumError, msg=(profile, shape)) as ctx:
                self.section(profile, **shape)
            self.assertIn(words, str(ctx.exception))

    def test_faces(self):
        import math
        face = core._cs_param_face
        # An I shape without fillets: two flanges and the web between them; its outline 4b + 2h - 2w.
        a, p = face(_Profile("IfcIShapeProfileDef", OverallWidth=0.2, OverallDepth=0.3, WebThickness=0.01, FlangeThickness=0.02, FilletRadius=None))
        self.assertAlmostEqual(a, 2 * 0.2 * 0.02 + 0.26 * 0.01)
        self.assertAlmostEqual(p, 4 * 0.2 + 2 * 0.3 - 2 * 0.01)
        # Its four fillets add (4 - pi) r^2 and take 8r - 2 pi r off the outline.
        a2, p2 = face(_Profile("IfcIShapeProfileDef", OverallWidth=0.2, OverallDepth=0.3, WebThickness=0.01, FlangeThickness=0.02, FilletRadius=0.01))
        self.assertAlmostEqual(a2 - a, (4 - math.pi) * 1e-4)
        self.assertAlmostEqual(p - p2, (8 - 2 * math.pi) * 0.01)
        self.assertAlmostEqual(face(_Profile("IfcLShapeProfileDef", Depth=0.1, Width=0.08, Thickness=0.01, FilletRadius=None))[0], 0.01 * (0.18 - 0.01))
        self.assertAlmostEqual(face(_Profile("IfcTShapeProfileDef", Depth=0.1, FlangeWidth=0.1, WebThickness=0.01, FlangeThickness=0.01, FilletRadius=None))[1], 0.4)
        a, p = face(_Profile("IfcRectangleHollowProfileDef", XDim=0.1, YDim=0.2, WallThickness=0.005, InnerFilletRadius=None))
        self.assertAlmostEqual(a, 0.02 - 0.09 * 0.19)
        self.assertAlmostEqual(p, 0.6, msg="a tube's outside")
        a, p = face(_Profile("IfcCircleHollowProfileDef", Radius=0.05, WallThickness=0.005))
        self.assertAlmostEqual(a, math.pi * (0.0025 - 0.045 ** 2))
        self.assertIsNone(face(_Profile("IfcRectangleProfileDef", XDim=1, YDim=1)), "a solid rectangle is read as before")


@unittest.skipUnless(HAS_IFCOPENSHELL, "IfcOpenShell is not installed")
class DerivedGlobalIdTest(unittest.TestCase):
    OPS = [{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None}] + [
        {"tool": "create_wall", "storey": "Plan 1", "start": a, "end": b, "thickness": 0.2, "height": 3}
        for a, b in (([0, 0], [6, 0]), ([6, 0], [6, 4]), ([6, 4], [0, 4]), ([0, 4], [0, 0]))]

    def made(self, changeset_id=None, model=None):
        model = model or base_model()
        cs = core.ChangeSet(model, changeset_id=changeset_id)
        cs.apply(self.OPS)
        return model, cs

    def test_formula(self):
        """SHA-256 of '<id>:<step>:<n>', its first 128 bits with the bits of a UUID version 8, compressed."""
        import hashlib
        import uuid
        import ifcopenshell.guid
        g = core.derived_global_id("cs-1", 2, 3)
        u = uuid.UUID(ifcopenshell.guid.expand(g))
        self.assertEqual((u.version, u.variant), (8, uuid.RFC_4122))
        digest = hashlib.sha256(b"cs-1:2:3").digest()[:16]
        self.assertEqual(u.bytes[:6] + u.bytes[7:8] + u.bytes[9:], digest[:6] + digest[7:8] + digest[9:])
        self.assertEqual((u.bytes[6] & 0x0F, u.bytes[8] & 0x3F), (digest[6] & 0x0F, digest[8] & 0x3F))
        self.assertNotEqual(g, core.derived_global_id("cs-1", 2, 4))
        self.assertNotEqual(g, core.derived_global_id("cs-2", 2, 3))

    def test_same_steps_same_global_ids(self):
        """The same steps on two bases give the same GlobalIds, all of them derived; without an id they are random."""
        a, b = self.made("cs-1")[1], self.made("cs-1")[1]
        self.assertTrue(a.global_ids())
        self.assertEqual(a.global_ids(), b.global_ids())
        self.assertEqual([x[:2] for x in a.global_ids()][:2], [[1, 1], [1, 2]], "counted from 1")
        self.assertTrue(any(x[0] == 0 for x in a.global_ids()), "the work after the steps is step 0")
        model, c = self.made(None)
        self.assertEqual(c.derived, [])
        self.assertFalse({x[3] for x in a.global_ids()} & {e.GlobalId for e in model.by_type("IfcRoot")})

    def test_refused_when_the_model_has_it(self):
        """The same change set applied again to its own result is refused at its first GlobalId, which the error names, also
        when the GlobalId is made by the work after the steps."""
        model, cs = self.made("cs-1")
        with self.assertRaises(core.ModelOpsError) as caught:
            core.ChangeSet(model, changeset_id="cs-1").apply(self.OPS)
        self.assertEqual(caught.exception.global_id, next(x[3] for x in cs.global_ids() if x[0] == 2))
        self.assertRegex(str(caught.exception), r"^step 2 \(create_wall\): the GlobalId ")
        import ifcopenshell.guid
        again = core.ChangeSet(model, changeset_id="cs-1")
        again.join_walls = lambda: ifcopenshell.guid.new()  # a join made after the steps, as cs-1 made its first
        with self.assertRaises(core.ModelOpsError) as caught:
            again.apply([])
        self.assertEqual(caught.exception.global_id, next(x[3] for x in cs.global_ids() if x[0] == 0))
        self.assertEqual(again.notes, [], "refused, not noted")
        self.made("cs-2", model)

    def test_only_the_applying_thread(self):
        """Outside the steps, and in another thread during a step, ifcopenshell.guid.new gives random GlobalIds."""
        import threading
        import ifcopenshell.guid
        seen = []
        original = core._ChangeSet.op_create_wall

        def wall(cs, op):
            t = threading.Thread(target=lambda: seen.append(ifcopenshell.guid.new()))
            t.start()
            t.join()
            return original(cs, op)

        core._ChangeSet.op_create_wall = wall
        try:
            cs = self.made("cs-1")[1]
        finally:
            core._ChangeSet.op_create_wall = original
        self.assertEqual(len(seen), 4)
        self.assertFalse(set(seen) & {x[3] for x in cs.global_ids()})
        self.assertEqual(cs.global_ids(), self.made("cs-1")[1].global_ids())
        self.assertNotEqual(ifcopenshell.guid.new(), ifcopenshell.guid.new())

    def test_id_checked(self):
        for bad in ("", " ", "x" * 201, 7):
            with self.subTest(repr(bad)[:12]):
                with self.assertRaises(core.ModelOpsError):
                    core.ChangeSet(base_model(), changeset_id=bad)


@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class StepLogTest(unittest.TestCase):
    OPS = DerivedGlobalIdTest.OPS + [
        {"tool": "set_properties", "ids": ["new-1"], "pset": "Pset_WallCommon", "properties": {"FireRating": "EI 60"}},
        {"tool": "delete_elements", "ids": ["new-4"], "confirm": True}]

    def test_what_each_step_did(self):
        """One record per step and one for the work after the steps (step 0): the rooted classes and the resources it made, and
        the elements it created, changed and deleted by STEP id."""
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.OPS[:-1])
        wall_4 = cs.refs["new-4"].id()
        cs.apply(self.OPS[-1:])
        log = cs.step_log
        self.assertEqual([(r["step"], r["tool"]) for r in log],
                         [(1, "create_storeys_and_grid"), (2, "create_wall"), (3, "create_wall"), (4, "create_wall"), (5, "create_wall"),
                          (6, "set_properties"), (0, None), (7, "delete_elements"), (0, None)])
        wall = log[1]
        made = dict(wall["made"])
        self.assertEqual(made.get("IfcWall"), 1)
        self.assertIn("IfcRelContainedInSpatialStructure", made, "the storey's first element")
        self.assertIn("IfcExtrudedAreaSolid", dict(wall["resources"]))
        self.assertNotIn("IfcCartesianPoint", made, "resources apart from the rooted")
        self.assertEqual(wall["instances"], sum(made.values()) + sum(n for _, n in wall["resources"]))
        self.assertEqual(wall["created"], [cs.refs["new-1"].id()])
        self.assertEqual(wall["resources"], sorted(wall["resources"], key=lambda x: (-x[1], x[0])), "the most made first")
        self.assertNotIn("IfcRelContainedInSpatialStructure", dict(log[2]["made"]), "the second wall goes into the same one")
        props = log[5]
        self.assertEqual(props["created"], [])
        self.assertEqual(props["changed"], [cs.refs["new-1"].id()], "a wall the change set created, changed by a later step")
        self.assertIn("IfcPropertySet", dict(props["made"]))
        self.assertIn("IfcPropertySingleValue", dict(props["resources"]))
        self.assertIn("IfcRelConnectsPathElements", dict(log[6]["made"]), "the joins are made after the steps")
        gone = log[7]
        self.assertEqual(gone["deleted"], [wall_4])
        self.assertEqual(gone["made"], [])
        self.assertFalse(any(_is_guard(e) for e in model), "no guard in a model that was not held")

    def test_guard_not_counted(self):
        """A guard made while the steps run is not among what a step made."""
        model = base_model()
        core._ifc_hold_ids(model, known=int(model.get_max_id()) + 50)
        cs = core.ChangeSet(model)
        cs.apply(self.OPS[:2])
        self.assertTrue(all(c != "IfcDocumentReference" for r in cs.step_log for c, _ in r["made"]))


@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class HistoryTest(unittest.TestCase):
    APP = {"identifier": "Prov", "name": "Provprogrammet", "version": "1.0", "developer": "Provbolaget"}

    def test_owner_history_per_change_set(self):
        """What a change set made shares one history ADDED, a changed element gets a MODIFIED copy of the one it had with its
        creation date kept, the owner names no person, and the application and the user are made once."""
        model = base_model()
        cs = core.ChangeSet(model, history={"application": self.APP, "time": 1000})
        cs.apply(DerivedGlobalIdTest.OPS)
        walls = model.by_type("IfcWall")
        added = {w.OwnerHistory for w in walls}
        self.assertEqual(len(added), 1)
        h = added.pop()
        self.assertEqual((h.ChangeAction, h.CreationDate, h.LastModifiedDate, h.State), ("ADDED", 1000, 1000, "READWRITE"))
        self.assertEqual((h.OwningApplication.ApplicationIdentifier, h.OwningApplication.Version), ("Prov", "1.0"))
        person = h.OwningUser.ThePerson
        self.assertEqual((person[0], person.FamilyName, person.GivenName), ("user", "User", None), "a neutral user, no person's name")
        self.assertEqual(h.OwningUser.TheOrganization.Name, "Provbolaget")
        rels = [r for r in model.by_type("IfcRelContainedInSpatialStructure") if r.id() > 0]
        self.assertTrue(all(r.OwnerHistory == h for r in rels), "the relationships it made too")
        self.assertIsNone(model.by_type("IfcProject")[0].OwnerHistory, "what was there before is not touched")
        wall = walls[0]
        cs2 = core.ChangeSet(model, history={"application": self.APP, "time": 2000})
        cs2.apply([{"tool": "set_properties", "ids": [wall.GlobalId], "pset": "Pset_WallCommon", "properties": {"FireRating": "EI 60"}}])
        m = wall.OwnerHistory
        self.assertEqual((m.ChangeAction, m.CreationDate, m.LastModifiedDate), ("MODIFIED", 1000, 2000), "the creation date kept")
        self.assertEqual(m.OwningUser, h.OwningUser)
        self.assertEqual(sum(1 for w in walls if w.OwnerHistory == h), len(walls) - 1, "the other walls as they were")
        self.assertEqual(len(model.by_type("IfcApplication")), 1)
        self.assertEqual(len(model.by_type("IfcPerson")), 1)
        pset = [r.RelatingPropertyDefinition for r in wall.IsDefinedBy if r.RelatingPropertyDefinition.Name == "Pset_WallCommon"][0]
        self.assertEqual(pset.OwnerHistory, h, "the common set the first change set made keeps its history; the element tells the change")
        self.assertTrue(all(model.get_total_inverses(x) for x in model.by_type("IfcOwnerHistory")), "no history left unused")
        for x in model.by_type("IfcOwnerHistory"):
            self.assertTrue(x.LastModifiedDate is not None or x.ChangeAction in (None, "NOTDEFINED", "NOCHANGE"), "IFC4's CorrectChangeAction")
        import ifcopenshell.validate
        logger = ifcopenshell.validate.json_logger()
        # IfcOpenShell runs the schema's EXPRESS rules with pytest's assertion rewriting; without pytest the schema is checked.
        ifcopenshell.validate.validate(model, logger, express_rules=importlib.util.find_spec("_pytest") is not None)
        about = [x for x in logger.statements if isinstance(x, dict) and x.get("instance") is not None and x["instance"].is_a() in ("IfcOwnerHistory", "IfcPerson", "IfcApplication")]
        self.assertEqual(about, [], "the histories hold IFC's rules")

    def test_application_of_another_version(self):
        """A file with the application in another version keeps both: the new one is identified with its version too, since IFC
        makes the identifier unique (UR1) and the full name with the version (UR2); the same version again reuses it."""
        model = base_model()
        old = model.create_entity("IfcApplication", model.create_entity("IfcOrganization", "Provbolaget", "Provbolaget"), "0.9", "Provprogrammet", "Prov")
        model.create_entity("IfcOwnerHistory", model.create_entity("IfcPersonAndOrganization", model.create_entity("IfcPerson", "user", "User"), old.ApplicationDeveloper),
                            old, ChangeAction="NOCHANGE", CreationDate=1)
        for when in (1000, 2000):
            core.ChangeSet(model, history={"application": self.APP, "time": when}).apply([{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan %d" % when, "elevation": when / 1000.0}]}])
        apps = sorted((x.ApplicationIdentifier, x.Version) for x in model.by_type("IfcApplication"))
        self.assertEqual(apps, [("Prov", "0.9"), ("Prov 1.0", "1.0")])
        import ifcopenshell.validate
        logger = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(model, logger)
        self.assertEqual([x for x in logger.statements if "IfcApplication" in str(x.get("message", "")) or (x.get("instance") is not None and x["instance"].is_a("IfcApplication"))], [])

    def test_without_history_as_before(self):
        model = base_model()
        core.ChangeSet(model).apply(DerivedGlobalIdTest.OPS)
        self.assertEqual(len(model.by_type("IfcOwnerHistory")), 0)

    def test_history_checked(self):
        for bad in ({"application": {}}, {"application": dict(self.APP, version="")}, {"application": self.APP, "time": -1},
                    {"application": self.APP, "time": 1.5}, "x"):
            with self.subTest(bad=bad):
                with self.assertRaises(core.ModelOpsError):
                    core.ChangeSet(base_model(), history=bad)


@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class MaterialTest(unittest.TestCase):
    """set_material (1.5.0): a material's category, density and library resource on IFC's own places."""
    TYPE = [{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None},
            {"tool": "define_type", "kind": "slab", "name": "BJ1", "predefined_type": "FLOOR",
             "layers": [{"material": "Concrete", "thickness": 0.25, "category": None, "role": "load_bearing"}]}]
    DB = {"library": "Example climate database", "version": "2.0", "date": "2026-01-15", "library_uri": "https://example.org/climate/2.0",
          "code": "R-042", "name": "Concrete, building", "uri": None}

    def step(self, **kw):
        return dict({"tool": "set_material", "material": "Concrete", "category": None, "density": None, "resource": None}, **kw)

    def applied(self, steps, schema="IFC4X3_ADD2"):
        model = base_model(schema)
        cs = core.ChangeSet(model)
        cs.apply(self.TYPE + steps)
        return model, cs

    def test_category_density_and_resource(self):
        """IFC 4.3: the category, MassDensity in the material's Pset_MaterialCommon, and the resource as an IfcLibraryReference whose
        address names the version, so without an IfcLibraryInformation, related to the material by an IfcExternalReferenceRelationship."""
        model, cs = self.applied([self.step(category="concrete", density=2400, resource=self.DB)])
        mat = next(m for m in model.by_type("IfcMaterial") if m.Name == "Concrete")
        self.assertEqual(mat.Category, "concrete")
        ref = model.by_type("IfcLibraryReference")
        self.assertEqual([(r.Identification, r.Name, r.Location, r.Description, r.ReferencedLibrary) for r in ref],
                         [("R-042", "Concrete, building", "https://example.org/climate/2.0", "Example climate database", None)])
        self.assertEqual(list(model.by_type("IfcLibraryInformation")), [], "IFC 4.3 discourages it, and the address names the version")
        rel = model.by_type("IfcExternalReferenceRelationship")
        self.assertEqual([(r.RelatingReference, list(r.RelatedResourceObjects)) for r in rel], [(ref[0], [mat])])
        facts = core.facts(model)
        concrete = next(m for m in facts["materials"] if m["material"] == "Concrete")
        self.assertEqual(concrete, {"material": "Concrete", "category": "concrete", "properties": {"Pset_MaterialCommon.MassDensity": 2400.0},
                                    "references": [{"library": "Example climate database", "version": None, "code": "R-042",
                                                    "name": "Concrete, building", "uri": "https://example.org/climate/2.0"}]})
        self.assertEqual(cs.step_log[2]["changed"], [mat.id()], "the material is what the step changed")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])

    def test_resource_replaced_within_its_library(self):
        """Another resource of the same library replaces the first, which goes when nothing else uses it; one of another library
        is kept beside it; the same resource twice is one reference."""
        other = dict(self.DB, library="Another database", code="X-1", library_uri="https://example.org/other/7", version="7")
        model, _ = self.applied([self.step(resource=self.DB), self.step(resource=dict(self.DB, code="R-043", name="Concrete, low carbon")),
                                 self.step(resource=other), self.step(resource=other)])
        refs = sorted((r.Description, r.Identification) for r in model.by_type("IfcLibraryReference"))
        self.assertEqual(refs, [("Another database", "X-1"), ("Example climate database", "R-043")])
        self.assertEqual(len(model.by_type("IfcExternalReferenceRelationship")), 2)

    def test_library_information_where_needed(self):
        """IFC 4.3 writes the IfcLibraryInformation when the address does not name the version; IFC4 always does, with the date."""
        bare = dict(self.DB, library_uri="https://example.org/climate")
        model, _ = self.applied([self.step(resource=bare)])
        info = model.by_type("IfcLibraryInformation")
        self.assertEqual([(i.Name, i.Version, i.VersionDate, i.Location) for i in info],
                         [("Example climate database", "2.0", "2026-01-15T00:00:00", "https://example.org/climate")])
        self.assertEqual(model.by_type("IfcLibraryReference")[0].Description, None, "the library names itself")
        model, cs = self.applied([self.step(density=2400, resource=self.DB)], schema="IFC4")
        info = model.by_type("IfcLibraryInformation")
        self.assertEqual([(i.Name, i.Version, i.VersionDate) for i in info], [("Example climate database", "2.0", "2026-01-15T00:00:00")])
        concrete = next(m for m in core.facts(model)["materials"] if m["material"] == "Concrete")
        self.assertEqual([(r["library"], r["version"], r["code"]) for r in concrete["references"]], [("Example climate database", "2.0", "R-042")])
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])

    def test_density_in_the_file_unit(self):
        """A project whose unit of mass density is g/cm³ takes 2400 kg/m³ as 2.4."""
        import ifcopenshell.api.unit
        model = base_model()
        gram = model.create_entity("IfcSIUnit", UnitType="MASSUNIT", Name="GRAM")
        cm = model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="CENTI", Name="METRE")
        unit = model.create_entity("IfcDerivedUnit", UnitType="MASSDENSITYUNIT", Elements=[
            model.create_entity("IfcDerivedUnitElement", Unit=gram, Exponent=1), model.create_entity("IfcDerivedUnitElement", Unit=cm, Exponent=-3)])
        ifcopenshell.api.unit.assign_unit(model, units=[unit])
        core.ChangeSet(model).apply(self.TYPE + [self.step(density=2400)])
        concrete = next(m for m in core.facts(model)["materials"] if m["material"] == "Concrete")
        self.assertEqual(concrete["properties"], {"Pset_MaterialCommon.MassDensity": 2.4})

    def test_ifc2x3(self):
        """IFC2X3 takes the density in IfcExtendedMaterialProperties and has no place for the category or the resource: a note."""
        import ifcopenshell
        import ifcopenshell.api.material
        import ifcopenshell.guid
        model = ifcopenshell.file(schema="IFC2X3")
        units = model.create_entity("IfcUnitAssignment", Units=[model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE")])
        history = model.create_entity("IfcOwnerHistory", ChangeAction="ADDED", CreationDate=0)
        model.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new(), OwnerHistory=history, Name="P", UnitsInContext=units)
        ifcopenshell.api.material.add_material(model, name="Concrete")
        cs = core.ChangeSet(model)
        cs.apply([self.step(category="concrete", density=2400, resource=self.DB)])
        self.assertEqual(core.facts(model)["materials"], [{"material": "Concrete", "category": None,
                                                           "properties": {"Pset_MaterialCommon.MassDensity": 2400.0}, "references": []}])
        self.assertTrue(any("the category and the resource of Concrete were left out" in n for n in cs.notes), cs.notes)

    def test_refused(self):
        for bad, words in ((self.step(material="Clay", density=1800), "no material named 'Clay'"),
                           (self.step(), "give a category, a density, a resource"),
                           (self.step(category="mud"), "category must be"),
                           (self.step(density=0), "above 0"),
                           (self.step(density=40000), "at most"),
                           (self.step(resource=dict(self.DB, name=" ")), "its own name"),
                           (self.step(resource=dict(self.DB, date="15/1/2026")), "YYYY-MM-DD"),
                           (self.step(resource=dict(self.DB, publisher="X")), "no field publisher")):
            with self.subTest(words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    self.applied([bad])
                self.assertIn(words, str(caught.exception))
                self.assertIn("(set_material)", str(caught.exception))


@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class RemoveClassificationTest(unittest.TestCase):
    """remove_classification (1.6.0): a class off elements or types, by code, by name or every class of a system."""
    BASE = [{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None},
            {"tool": "define_type", "kind": "wall", "name": "YV1", "layers": [{"material": "Concrete", "thickness": 0.2, "category": None, "role": None}]},
            {"tool": "create_wall", "storey": "Plan 1", "start": [0, 0], "end": [4, 0], "thickness": None, "height": 3, "type": "new-1"},
            {"tool": "create_wall", "storey": "Plan 1", "start": [4, 0], "end": [4, 4], "thickness": 0.2, "height": 3}]

    @staticmethod
    def cls(ids, system, code, name):
        return {"tool": "set_classification", "ids": ids, "system": system, "code": code, "name": name, "uri": None}

    @staticmethod
    def rm(ids, system, code=None, name=None):
        return {"tool": "remove_classification", "ids": ids, "system": system, "code": code, "name": name}

    def classes(self, model, cs, ref):
        e = cs.refs[ref]
        out = []
        for rel in getattr(e, "HasAssociations", None) or ():
            if rel.is_a("IfcRelAssociatesClassification"):
                r = rel.RelatingClassification
                out.append((r.ReferencedSource.Name, r.Identification, r.Name))
        return sorted(out, key=lambda c: tuple(x or "" for x in c))

    def test_by_code_name_and_system(self):
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE + [self.cls(["new-2", "new-3"], "System A", "21", "Outer walls"), self.cls(["new-2"], "System B", "31", "Walls"),
                              self.cls(["new-2"], "System B", None, "Bearing")])
        cs.apply([self.rm(["new-2"], "System A", code="21")])
        self.assertEqual(self.classes(model, cs, "new-2"), [("System B", None, "Bearing"), ("System B", "31", "Walls")])
        self.assertEqual(self.classes(model, cs, "new-3"), [("System A", "21", "Outer walls")], "the other wall keeps it")
        cs.apply([self.rm(["new-3"], "System A", code="21")])
        self.assertEqual([r.Identification for r in model.by_type("IfcClassificationReference") if r.ReferencedSource.Name == "System A"], [],
                         "a class nothing has any more goes")
        self.assertIn("System A", [c.Name for c in model.by_type("IfcClassification")], "the system stays")
        cs.apply([self.rm(["new-2"], "System B", name="Bearing")])
        self.assertEqual(self.classes(model, cs, "new-2"), [("System B", "31", "Walls")])
        cs.apply([self.rm(["new-2"], "System B")])
        self.assertEqual(self.classes(model, cs, "new-2"), [], "every class of the system")
        self.assertEqual([r for r in cs.step_log if r["tool"]][-1]["changed"], [cs.refs["new-2"].id()])
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])

    def test_type_keeps_its_class(self):
        """A class the type gives is the type's: taking it off the occurrence names the type in a note, and off the type it goes."""
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE + [self.cls(["new-1"], "System A", "21", "Outer walls")])
        cs.apply([self.rm(["new-2"], "System A", code="21")])
        self.assertTrue(any("through its type 'YV1'" in n for n in cs.notes), cs.notes)
        self.assertEqual(self.classes(model, cs, "new-1"), [("System A", "21", "Outer walls")])
        cs.apply([self.rm(["new-1"], "System A", code="21")])
        self.assertEqual(self.classes(model, cs, "new-1"), [])

    def test_hierarchy(self):
        """parents (1.7.0) hang a class in its system's hierarchy, a parent found by its code or made, and one found under the
        system is hung where the call says; taking the class off takes the classes above it that nothing else uses."""
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE + [self.cls(["new-3"], "System A", "21", "Walls")])
        top, walls = {"code": "2", "name": "Building elements", "uri": None}, {"code": "21", "name": "Walls", "uri": None}
        step = dict(self.cls(["new-2"], "System A", "21.11", "Bearing outer walls"), parents=[top, walls])
        cs.apply([step, dict(self.cls(["new-3"], "System A", "21.12", "Other outer walls"), parents=[top, walls])])
        refs = {r.Identification: r for r in model.by_type("IfcClassificationReference")}
        self.assertEqual(sorted(refs), ["2", "21", "21.11", "21.12"], "the class 21 found, not made again")
        self.assertEqual(refs["21.11"].ReferencedSource, refs["21"])
        self.assertEqual(refs["21.12"].ReferencedSource, refs["21"])
        self.assertEqual(refs["21"].ReferencedSource, refs["2"], "the class found under the system is hung under its parent")
        self.assertTrue(refs["2"].ReferencedSource.is_a("IfcClassification"))
        self.assertEqual(refs["2"].Name, "Building elements")
        self.assertEqual(core.facts(model)["class_parents"],
                         {"System A 21": "2", "System A 21.11": "21", "System A 21.12": "21"})
        cs.apply([self.rm(["new-2"], "System A", code="21.11")])
        self.assertEqual(sorted(r.Identification for r in model.by_type("IfcClassificationReference")), ["2", "21", "21.12"], "21 still holds 21.12")
        cs.apply([self.rm(["new-3"], "System A", code="21.12"), self.rm(["new-3"], "System A", code="21")])
        self.assertEqual([r.Identification for r in model.by_type("IfcClassificationReference")], [], "the classes above went with the last")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        for bad, words in ((dict(step, parents=[top, top]), "none may repeat"), (dict(step, parents=[{"code": "21.11", "name": None, "uri": None}]), "none may repeat"),
                           (dict(step, parents=[{"code": None, "name": None, "uri": None}]), "parent 1 needs a code or a name"),
                           (dict(step, parents="2"), "parents is a list"), (dict(step, parents=[top] * 17), "at most 16 parents"),
                           (dict(step, parents=[{"code": "2", "label": "x"}]), "parent 1 is an object")):
            with self.subTest(words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    cs.apply([bad])
                self.assertIn(words, str(caught.exception))

    def test_spatial_structure(self):
        """The site, the building and a storey take classes, as Praxi wants; a material does not, and neither does assign put the
        spatial structure in a storey or give it a material (1.6.1)."""
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE)
        site, building = model.by_type("IfcSite")[0], model.by_type("IfcBuilding")[0]
        storey = model.by_type("IfcBuildingStorey")[0]
        cs.apply([self.cls([site.id(), building.id(), storey.id()], "System C", "B1", "Residential building")])
        cs.refs["site"], cs.refs["storey"] = site, storey
        for ref in ("site", "storey"):
            self.assertEqual(self.classes(model, cs, ref), [("System C", "B1", "Residential building")])
        cs.apply([self.rm([storey.id()], "System C", code="B1")])
        self.assertEqual(self.classes(model, cs, "storey"), [])
        concrete = next(m for m in model.by_type("IfcMaterial") if m.Name == "Concrete")
        for bad, words in ((self.cls([concrete.id()], "System C", "M1", "Concrete"), "is an IfcMaterial: a class goes on elements, types and the spatial structure"),
                           ({"tool": "assign", "ids": [storey.id()], "storey": "Plan 1", "material": None}, "is part of the spatial structure"),
                           ({"tool": "assign", "ids": [site.id()], "storey": None, "material": "Gravel"}, "is part of the spatial structure"),
                           ({"tool": "assign", "ids": ["new-1"], "storey": "Plan 1", "material": None}, "only an occurrence is contained in a storey")):
            with self.subTest(words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    cs.apply([bad])
                self.assertIn(words, str(caught.exception))
        cs.apply([{"tool": "assign", "ids": ["new-1"], "storey": None, "material": "Concrete"}])
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])

    def test_refused(self):
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE + [self.cls(["new-2"], "System A", "21", "Outer walls")])
        for bad, words in ((self.rm(["new-2"], "System B"), "none of the elements has a class of System B"),
                           (self.rm(["new-2"], "System A", code="22"), "none of the elements has the class 22 of System A"),
                           (self.rm(["new-2"], " "), "system is required")):
            with self.subTest(words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    cs.apply([bad])
                self.assertIn(words, str(caught.exception))


@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class MaterialClassificationTest(unittest.TestCase):
    """materials (1.8.0) in set_classification and remove_classification: a class on the model's materials by name, written as an
    IfcExternalReferenceRelationship from the IfcClassificationReference, as IfcRelAssociatesClassification relates no resource."""
    BASE = RemoveClassificationTest.BASE

    @staticmethod
    def cls(system, code, name, materials, ids=None):
        return {"tool": "set_classification", "ids": ids, "materials": materials, "system": system, "code": code, "name": name, "uri": None}

    @staticmethod
    def rm(system, materials, code=None, ids=None):
        return {"tool": "remove_classification", "ids": ids, "materials": materials, "system": system, "code": code, "name": None}

    @staticmethod
    def material_classes(model, name):
        out = []
        for m in model.by_type("IfcMaterial"):
            if m.Name != name:
                continue
            for rel in m.HasExternalReferences or ():
                r = rel.RelatingReference
                if r.is_a("IfcClassificationReference"):
                    out.append((r.ReferencedSource.Name, r.Identification, r.Name))
        return sorted(out)

    def test_set_and_remove(self):
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE + [{"tool": "assign", "ids": ["new-3"], "storey": None, "material": "Gravel"}])
        cs.apply([self.cls("System M", "M.21", "Concrete", ["Concrete"]), self.cls("System M", "M.21", "Concrete", ["Gravel"], ids=["new-2"])])
        self.assertEqual(self.material_classes(model, "Concrete"), [("System M", "M.21", "Concrete")])
        self.assertEqual(self.material_classes(model, "Gravel"), [("System M", "M.21", "Concrete")])
        refs = [r for r in model.by_type("IfcClassificationReference") if r.Identification == "M.21"]
        self.assertEqual(len(refs), 1, "one class for both materials and the wall")
        rels = model.by_type("IfcExternalReferenceRelationship")
        self.assertEqual(len(rels), 1, "the second material joins the class's relationship")
        self.assertEqual(sorted(m.Name for m in rels[0].RelatedResourceObjects), ["Concrete", "Gravel"])
        self.assertEqual([o.id() for r in model.by_type("IfcRelAssociatesClassification") if r.RelatingClassification == refs[0] for o in r.RelatedObjects], [cs.refs["new-2"].id()],
                         "the wall by its id, the materials not through IfcRelAssociatesClassification")
        wall = cs.refs["new-2"]
        self.assertEqual(core.facts(model)["classification"]["System M M.21"], sorted(["IfcMaterial Concrete", "IfcMaterial Gravel", "%s %s" % (wall.is_a(), wall.Name)]))
        changed = [r for r in cs.step_log if r["tool"]][-2]["changed"]
        self.assertEqual(changed, [m.id() for m in model.by_type("IfcMaterial") if m.Name == "Concrete"], "the step changed the material")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        cs.apply([self.rm("System M", ["Concrete"], code="M.21")])
        self.assertEqual(self.material_classes(model, "Concrete"), [])
        self.assertEqual(self.material_classes(model, "Gravel"), [("System M", "M.21", "Concrete")], "the other material keeps it")
        cs.apply([self.rm("System M", ["Gravel"], ids=["new-2"])])
        self.assertEqual(list(model.by_type("IfcExternalReferenceRelationship")), [], "a relationship without materials goes")
        self.assertEqual(list(model.by_type("IfcClassificationReference")), [], "a class nothing has any more goes")
        self.assertIn("System M", [c.Name for c in model.by_type("IfcClassification")], "the system stays")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])

    def test_ifc2x3(self):
        """IFC2X3 has no place for a material's class: a note, and the elements of the step still get theirs."""
        import ifcopenshell
        import ifcopenshell.api.material
        import ifcopenshell.guid
        model = ifcopenshell.file(schema="IFC2X3")
        units = model.create_entity("IfcUnitAssignment", Units=[model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE")])
        history = model.create_entity("IfcOwnerHistory", ChangeAction="ADDED", CreationDate=0)
        model.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new(), OwnerHistory=history, Name="P", UnitsInContext=units)
        ifcopenshell.api.material.add_material(model, name="Concrete")
        cs = core.ChangeSet(model)
        cs.apply([self.cls("System M", "M.21", "Concrete", ["Concrete"])])
        self.assertTrue(any("IFC2X3 has no place for a material's class" in n for n in cs.notes), cs.notes)
        self.assertEqual(list(model.by_type("IfcClassificationReference")), [])

    def test_refused(self):
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE)
        for bad, words in ((self.cls("System M", "M.21", "Concrete", None), "give ids (elements, types or the spatial structure), materials"),
                           (self.cls("System M", "M.21", "Clay", ["Clay"]), "the model has no material named 'Clay'; its materials are Concrete"),
                           (self.cls("System M", "M.21", "Concrete", []), "materials must be a list"),
                           (self.cls("System M", "M.21", "Concrete", "Concrete"), "materials must be a list"),
                           (self.rm("System M", ["Concrete"]), "none of the elements or materials has a class of System M"),
                           (self.rm("System M", None), "give ids (elements, types or the spatial structure), materials")):
            with self.subTest(words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    cs.apply([bad])
                self.assertIn(words, str(caught.exception))

@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class GroupTest(unittest.TestCase):
    """set_group (1.19.0): a zone of spaces and systems of elements, grouped by an IfcRelAssignsToGroup, a system serving its
    building, changed in place by name and taken apart again."""
    CORNERS = [[0, 0], [8, 0], [8, 6], [0, 6]]
    BASE = [{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None}] + [
        {"tool": "create_wall", "storey": "Plan 1", "start": a, "end": b, "thickness": 0.2, "height": 3}
        for a, b in zip(CORNERS, CORNERS[1:] + CORNERS[:1])] + [
        {"tool": "create_wall", "storey": "Plan 1", "start": [4, 0], "end": [4, 6], "thickness": 0.1, "height": 3},
        {"tool": "create_spaces", "storey": "Plan 1", "rooms": [{"at": [2, 3], "index": None, "name": "Kök", "long_name": None, "number": "101"},
                                                               {"at": [6, 3], "index": None, "name": "Rum", "long_name": None, "number": "102"}]},
        {"tool": "create_element", "storey": "Plan 1", "ifc_class": "IfcSanitaryTerminal", "predefined_type": "SINK", "object_type": None,
         "type": None, "name": "Diskho", "at": [1, 1], "z": 0.9, "rotation": None, "shape": {"profile": "rectangle", "x": 0.6, "y": 0.5,
         "radius": None, "outline": None, "depth": 0.2, "along": None}, "stair": None, "part_of": None, "host": None}]

    @staticmethod
    def group(kind, name, ids, predefined=None, long_name=None, remove=False):
        op = {"tool": "set_group", "kind": kind, "name": name, "ids": ids, "predefined_type": predefined, "long_name": long_name}
        if remove:
            op["remove"] = True
        return op

    def test_zone_and_systems(self):
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE + [self.group("zone", "Lgh 1101", ["new-6", "new-7"], long_name="Lägenhet 1101"),
                              self.group("system", "Spillvatten", ["new-8"], "DRAINAGE"),
                              self.group("system", "Stomme", ["new-1", "new-2"], "LOADBEARING"),
                              self.group("system", "Övrigt", ["new-5"])])
        zone = model.by_type("IfcZone")[0]
        self.assertEqual((zone.Name, zone.LongName), ("Lgh 1101", "Lägenhet 1101"))
        self.assertEqual(sorted(s.Name for r in zone.IsGroupedBy for s in r.RelatedObjects), ["101", "102"])
        self.assertFalse(getattr(zone, "ServicesBuildings", None), "a zone serves nothing")
        systems = {s.Name: s for s in model.by_type("IfcSystem") if not s.is_a("IfcZone")}
        self.assertEqual({k: (v.is_a(), getattr(v, "PredefinedType", None)) for k, v in systems.items()},
                         {"Spillvatten": ("IfcDistributionSystem", "DRAINAGE"), "Stomme": ("IfcBuildingSystem", "LOADBEARING"), "Övrigt": ("IfcSystem", None)})
        building = model.by_type("IfcBuilding")[0]
        for s in systems.values():
            self.assertEqual([b for r in s.ServicesBuildings for b in r.RelatedBuildings], [building], s.Name)
        # The same zone again: one more member, the same group and relation.
        before = zone.IsGroupedBy[0].GlobalId
        cs.apply([self.group("system", "Stomme", ["new-3"])])
        self.assertEqual(len(systems["Stomme"].IsGroupedBy[0].RelatedObjects), 3)
        self.assertEqual(zone.IsGroupedBy[0].GlobalId, before)
        # Taken apart: one member leaves, then the last, and the group goes with its relations.
        cs.apply([self.group("zone", "Lgh 1101", ["new-6"], remove=True)])
        self.assertEqual([s.Name for s in zone.IsGroupedBy[0].RelatedObjects], ["102"])
        cs.apply([self.group("system", "Spillvatten", ["new-8"], remove=True)])
        self.assertEqual([s.Name for s in model.by_type("IfcDistributionSystem")], [])
        self.assertEqual(len(model.by_type("IfcRelServicesBuildings")), 2)
        for bad, words in ((self.group("zone", "Z", ["new-1"]), "is not a space"),
                           (self.group("zone", "Z", ["new-6"], "HEATING"), "takes no predefined_type"),
                           (self.group("system", "V", ["new-1"], "HEATING"), "not a distribution element"),
                           (self.group("system", "V", ["new-8"], "TEAPOT"), "the type of no system"),
                           (self.group("system", "Stomme", ["new-1"], "HEATING"), "cannot take HEATING"),
                           (self.group("system", "V", ["new-6"]), "not an element"),
                           (self.group("zone", "Okänd", ["new-6"], remove=True), "no zone named")):
            with self.subTest(words=words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    cs.apply([bad])
                self.assertIn(words, str(caught.exception))


@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class ApprovalTest(unittest.TestCase):
    """set_approval (1.21.0): an IfcApproval related to the objects it approves by an IfcRelAssociatesApproval, such as a control
    area (a zone) released for construction; changed in place by its identifier or name, taken apart again, and in IFC2X3 with
    that schema's attributes and date."""
    BASE = GroupTest.BASE

    @staticmethod
    def approval(name, ids, identifier=None, status=None, level=None, date=None, description=None, remove=False):
        op = {"tool": "set_approval", "name": name, "identifier": identifier, "status": status, "level": level,
              "description": description, "date": date, "ids": ids}
        if remove:
            op["remove"] = True
        return op

    def test_release_a_control_area(self):
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE + [GroupTest.group("zone", "KO B2", ["new-6", "new-7"])])
        zone = model.by_type("IfcZone")[0]
        cs.apply([self.approval("Frisläppning KO B2", [zone.GlobalId, "new-1"], "KO-B2", "Granskad", "MMI 350", "2026-12-07")])
        approval = model.by_type("IfcApproval")[0]
        self.assertEqual((approval.Identifier, approval.Name, approval.Status, approval.Level, approval.TimeOfApproval),
                         ("KO-B2", "Frisläppning KO B2", "Granskad", "MMI 350", "2026-12-07T00:00:00"))
        rel = approval.ApprovedObjects[0]
        self.assertTrue(rel.is_a("IfcRelAssociatesApproval"))
        self.assertEqual(sorted(o.is_a() for o in rel.RelatedObjects), ["IfcWall", "IfcZone"])
        self.assertFalse(model.by_type("IfcPerson"), "no person is written")
        # The same identifier again: the status, level and date change in place, and one more object joins the same relation.
        cs.apply([self.approval("Frisläppning KO B2", ["new-2"], "KO-B2", "Frisläppt", "MMI 400", "2026-12-08")])
        self.assertEqual(len(model.by_type("IfcApproval")), 1)
        self.assertEqual((approval.Status, approval.Level, approval.TimeOfApproval), ("Frisläppt", "MMI 400", "2026-12-08T00:00:00"))
        self.assertEqual(len(model.by_type("IfcRelAssociatesApproval")), 1)
        self.assertEqual(len(rel.RelatedObjects), 3)
        # Taken apart: two objects leave, then the last, and the approval goes with its relation.
        cs.apply([self.approval("Frisläppning KO B2", ["new-1", "new-2"], "KO-B2", remove=True)])
        self.assertEqual([o.is_a() for o in rel.RelatedObjects], ["IfcZone"])
        cs.apply([self.approval("Frisläppning KO B2", [zone.GlobalId], "KO-B2", remove=True)])
        self.assertEqual((len(model.by_type("IfcApproval")), len(model.by_type("IfcRelAssociatesApproval"))), (0, 0))
        self.assertEqual(len(model.by_type("IfcZone")), 1, "the zone stays")
        for bad, words in ((self.approval(" ", ["new-1"]), "name is required"),
                           (self.approval("A", ["new-1"], date="7 dec"), "YYYY-MM-DD"),
                           (self.approval("Okänd", ["new-1"], remove=True), "no approval named")):
            with self.subTest(words=words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    cs.apply([bad])
                self.assertIn(words, str(caught.exception))

    def test_ifc2x3(self):
        model = base_model("IFC2X3")
        cs = core.ChangeSet(model)
        cs.apply(self.BASE[:2])
        with self.assertRaises(core.ModelOpsError) as caught:
            cs.apply([self.approval("Bygghandling", ["new-1"])])
        self.assertIn("IFC2X3 needs the approval's date", str(caught.exception))
        cs.apply([self.approval("Bygghandling", ["new-1"], status="Godkänd", level="Bygghandling", date="2026-12-07")])
        approval = model.by_type("IfcApproval")[0]
        self.assertEqual((approval.Identifier, approval.ApprovalStatus, approval.ApprovalLevel), ("Bygghandling", "Godkänd", "Bygghandling"))
        when = approval.ApprovalDateTime
        self.assertEqual((when.YearComponent, when.MonthComponent, when.DayComponent), (2026, 12, 7))
        cs.apply([self.approval("Bygghandling", ["new-1"], date="2026-12-09")])
        self.assertEqual([d.DayComponent for d in model.by_type("IfcCalendarDate")], [9], "the old date goes")
        cs.apply([self.approval("Bygghandling", ["new-1"], remove=True)])
        self.assertEqual((len(model.by_type("IfcApproval")), len(model.by_type("IfcCalendarDate"))), (0, 0))


@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class DocumentTest(unittest.TestCase):
    """set_document (1.9.0): a reference to a document outside the model, such as the detailed plan on the IfcSite, written as an
    IfcDocumentReference related by an IfcRelAssociatesDocument, reused by its identification and taken off again."""
    BASE = RemoveClassificationTest.BASE
    PLAN = {"name": "Detaljplan for Provby", "identification": "1280-P2020/1", "location": "https://example.org/plans/1280-P2020-1",
            "description": "Detailed plan"}

    @staticmethod
    def doc(ids, remove=False, **fields):
        op = {"tool": "set_document", "ids": ids, "name": None, "identification": None, "location": None, "description": None}
        op.update(fields)
        if remove:
            op["remove"] = True
        return op

    @staticmethod
    def on(model, e):
        return sorted((r.RelatingDocument.Identification or "", r.RelatingDocument.Name or "") for r in e.HasAssociations or ()
                      if r.is_a("IfcRelAssociatesDocument"))

    def test_set_reuse_and_remove(self):
        model = base_model()
        site = model.by_type("IfcSite")[0]
        guard = model.create_entity("IfcDocumentReference", Identification="7", Name=core.STEP_ID_GUARD)
        cs = core.ChangeSet(model)
        cs.apply(self.BASE + [self.doc([site.GlobalId], **self.PLAN)])
        refs = [r for r in model.by_type("IfcDocumentReference") if r != guard]
        self.assertEqual(len(refs), 1)
        ref = refs[0]
        self.assertEqual((ref.Location, ref.Identification, ref.Name, ref.Description),
                         (self.PLAN["location"], self.PLAN["identification"], self.PLAN["name"], "Detailed plan"))
        self.assertEqual(self.on(model, site), [("1280-P2020/1", "Detaljplan for Provby")])
        rel = model.by_type("IfcRelAssociatesDocument")[0]
        self.assertEqual(len(rel.GlobalId), 22)
        self.assertEqual(core.facts(model)["documents"], {"1280-P2020/1 | Detaljplan for Provby | %s" % self.PLAN["location"]: ["IfcSite %s" % site.Name]})
        # The same identification again: the reference is changed in place, and the wall joins the same relation.
        cs.apply([self.doc(["new-2"], identification="1280-P2020/1", name="Detaljplan for Provby, laga kraft", location=self.PLAN["location"])])
        self.assertEqual([r for r in model.by_type("IfcDocumentReference") if r != guard], [ref], "one reference")
        self.assertEqual(ref.Name, "Detaljplan for Provby, laga kraft")
        self.assertEqual(ref.Description, None, "the fields as given")
        self.assertEqual(len(model.by_type("IfcRelAssociatesDocument")), 1, "one relation")
        self.assertEqual(sorted(o.id() for o in rel.RelatedObjects), sorted([site.id(), cs.refs["new-2"].id()]))
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        cs.apply([self.doc([site.GlobalId], remove=True, identification="1280-P2020/1")])
        self.assertEqual(self.on(model, site), [], "off the site")
        self.assertEqual([o.id() for o in rel.RelatedObjects], [cs.refs["new-2"].id()], "the wall keeps it")
        cs.apply([self.doc(["new-2"], remove=True, identification="1280-P2020/1")])
        self.assertEqual(list(model.by_type("IfcRelAssociatesDocument")), [], "a relation without elements goes")
        self.assertEqual(list(model.by_type("IfcDocumentReference")), [guard], "a reference on nothing goes; the guard stays")
        self.assertNotIn("documents", core.facts(model), "no documents, no key")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])

    def test_by_location_and_name(self):
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE + [self.doc(["new-2"], location="https://example.org/a"), self.doc(["new-3"], location="https://example.org/a"),
                              self.doc(["new-2"], name="Drawing A"), self.doc(["new-3"], name="Drawing A")])
        self.assertEqual(sorted((r.Location or "", r.Name or "") for r in model.by_type("IfcDocumentReference")),
                         [("", "Drawing A"), ("https://example.org/a", "")], "one reference by location, one by name")
        self.assertEqual(len(model.by_type("IfcRelAssociatesDocument")), 2)

    def test_ifc2x3(self):
        import ifcopenshell
        import ifcopenshell.guid
        model = ifcopenshell.file(schema="IFC2X3")
        units = model.create_entity("IfcUnitAssignment", Units=[model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE")])
        history = model.create_entity("IfcOwnerHistory", ChangeAction="ADDED", CreationDate=0)
        project = model.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new(), OwnerHistory=history, Name="P", UnitsInContext=units)
        cs = core.ChangeSet(model)
        cs.apply([self.doc([project.id()], **self.PLAN)])
        ref = model.by_type("IfcDocumentReference")[0]
        self.assertEqual((ref.ItemReference, ref.Name, ref.Location), ("1280-P2020/1", self.PLAN["name"], self.PLAN["location"]))

    def test_refused(self):
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply(self.BASE)
        for bad, words in ((self.doc(["new-2"]), "name, identification or location is required"),
                           (self.doc(["new-2"], location="not an address"), "location must be an address"),
                           (self.doc(["new-2"], remove=True, identification="X-1"), "the model has no reference to that document"),
                           (self.doc([], name="A"), "ids must be a list")):
            with self.subTest(words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    cs.apply([bad])
                self.assertIn(words, str(caught.exception))


@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class LibraryTest(unittest.TestCase):
    """append_type, update_type, change_type and purge_unused (1.10.0): a type taken from a library keeps its GlobalId and its
    origin, is updated from a newer version of the library in place, occurrences change type, and what nothing uses is removed."""
    LAYERS = [{"material": "Gypsum", "thickness": 0.013, "category": None, "role": None},
              {"material": "Mineral wool", "thickness": 0.095, "category": None, "role": "insulation"}]
    URI = "https://example.org/libraries/walls"

    def library(self, insulation=0.095, schema="IFC4X3_ADD2", guid=None):
        """A library as the host opens it: a model of types made by the core, with the insulation as thick as given (and the type's
        GlobalId, for a later version of the library)."""
        lib = base_model(schema)
        layers = [dict(x) for x in self.LAYERS]
        layers[1]["thickness"] = insulation
        core.ChangeSet(lib).apply([{"tool": "define_type", "kind": "wall", "name": "YV-01", "layers": layers, "predefined_type": None}])
        if guid:
            lib.by_type("IfcWallType")[0].GlobalId = guid
        return lib

    @staticmethod
    def thickness(t):
        import ifcopenshell.util.element as el
        return round(sum(x.LayerThickness for x in el.get_material(t).MaterialLayers), 6)

    def test_append_update_change_and_purge(self):
        import ifcopenshell.util.element as el
        lib = self.library()
        held = lib.by_type("IfcWallType")[0]
        model = base_model()
        cs = core.ChangeSet(model, libraries={"Walls": {"file": lib, "uri": self.URI, "name": "Walls", "version": "2026-11", "date": "2026-11-30"}})
        cs.apply([{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None},
                  {"tool": "append_type", "library": "Walls", "type": "YV-01"},
                  {"tool": "create_wall", "storey": "Plan 1", "start": [0, 0], "end": [5, 0], "thickness": 0.108, "height": 2.7,
                   "name": "W1", "type": "new-1", "load_bearing": False, "status": "NEW"}])
        t = cs.refs["new-1"]
        wall = cs.refs["new-2"]
        self.assertEqual((t.is_a(), t.GlobalId, t.Name), ("IfcWallType", held.GlobalId, "YV-01"), "the library's GlobalId kept")
        self.assertEqual(self.thickness(t), 0.108)
        refs = [r.RelatingLibrary for r in t.HasAssociations if r.is_a("IfcRelAssociatesLibrary")]
        self.assertEqual([(r.Location, r.Identification, r.Name) for r in refs], [(self.URI, held.GlobalId, "YV-01")], "its origin")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        with self.assertRaises(core.ModelOpsError) as caught:
            cs.apply([{"tool": "append_type", "library": "Walls", "type": held.GlobalId}])
        self.assertIn("update_type takes", str(caught.exception))
        # A newer version of the library: the insulation thicker; the type and its wall follow, keeping their GlobalIds.
        guid, wall_guid = t.GlobalId, wall.GlobalId
        cs.libraries = {"Walls": {"file": self.library(0.145, guid=guid), "uri": self.URI, "name": "Walls", "version": "2026-12"}}
        cs.apply([{"tool": "update_type", "id": guid, "library": "Walls"}])
        self.assertEqual((t.GlobalId, self.thickness(t)), (guid, 0.158), "the type as the library's")
        usage = next(r.RelatingMaterial for r in wall.HasAssociations if r.is_a("IfcRelAssociatesMaterial"))
        self.assertEqual((wall.GlobalId, usage.ForLayerSet), (wall_guid, el.get_material(t)), "the wall on the new layers")
        self.assertAlmostEqual(usage.OffsetFromReferenceLine, -0.079, 6, msg="still centred on its axis")
        quantities = next(x["quantities"] for x in core.facts(model)["elements"] if x["element"] == "IfcWall W1")
        self.assertAlmostEqual(quantities["Qto_WallBaseQuantities.GrossFootPrintArea"], 5 * 0.158, 4, msg="its body as thick as the layers")
        self.assertEqual(len(model.by_type("IfcMaterialLayerSet")), 1, "the old layers gone")
        self.assertEqual(len([r for r in t.HasAssociations if r.is_a("IfcRelAssociatesLibrary")]), 1, "one origin")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        # Another type for the wall, and then the first, unused, purged.
        cs.apply([{"tool": "define_type", "kind": "wall", "name": "YV-02", "predefined_type": None,
                   "layers": [{"material": "Concrete", "thickness": 0.2, "category": "concrete", "role": None}]}])
        other = cs.refs["new-3"]
        cs.apply([{"tool": "change_type", "ids": [wall_guid], "type": other.GlobalId}])
        self.assertEqual(el.get_type(wall).Name, "YV-02")
        with self.assertRaises(core.ModelOpsError) as caught:
            cs.apply([{"tool": "purge_unused"}])
        self.assertIn("confirm", str(caught.exception))
        cs.apply([{"tool": "purge_unused", "confirm": True}])
        self.assertEqual([x.Name for x in model.by_type("IfcWallType")], ["YV-02"], "the unused type purged")
        self.assertEqual(len(model.by_type("IfcLibraryReference")), 0, "its origin with it")
        self.assertEqual(len(model.by_type("IfcMaterialLayerSet")), 1, "its layers with it")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])

    def test_ifc2x3(self):
        """IFC2X3's IfcLibraryReference has only Location, ItemReference and Name, and its IfcLibraryInformation lists the reference
        (1.12.1): the origin written so, updated to a newer version with the old information and its date gone, and purged."""
        lib = self.library(schema="IFC2X3")
        held = lib.by_type("IfcWallType")[0]
        model = base_model("IFC2X3")
        cs = core.ChangeSet(model, libraries={"Walls": {"file": lib, "uri": self.URI, "name": "Walls", "version": "2026-11", "date": "2026-11-30"}})
        cs.apply([{"tool": "append_type", "library": "Walls", "type": "YV-01"}])
        t = cs.refs["new-1"]
        ref = next(r.RelatingLibrary for r in t.HasAssociations if r.is_a("IfcRelAssociatesLibrary"))
        self.assertEqual((ref.Location, ref.ItemReference, ref.Name), (self.URI, held.GlobalId, "YV-01"), "its origin")
        info = ref.ReferenceIntoLibrary[0]
        date = info.VersionDate
        self.assertEqual((info.Name, info.Version, list(info.LibraryReference)), ("Walls", "2026-11", [ref]), "the library listing it")
        self.assertEqual((date.YearComponent, date.MonthComponent, date.DayComponent), (2026, 11, 30), "its date")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        cs.libraries = {"Walls": {"file": self.library(0.145, schema="IFC2X3", guid=t.GlobalId), "uri": self.URI, "name": "Walls", "version": "2026-12"}}
        cs.apply([{"tool": "update_type", "id": t.GlobalId, "library": "Walls"}])
        self.assertEqual([(x.Name, x.Version) for x in model.by_type("IfcLibraryInformation")], [("Walls", "2026-12")], "the newer version only")
        self.assertEqual((len(model.by_type("IfcLibraryReference")), len(model.by_type("IfcCalendarDate"))), (1, 0), "the old reference and date gone")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        cs.apply([{"tool": "purge_unused", "confirm": True}])
        self.assertEqual([len(model.by_type(c)) for c in ("IfcWallType", "IfcLibraryReference", "IfcLibraryInformation")], [0, 0, 0], "purged")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])

    def test_refused(self):
        model = base_model()
        for libraries, step, words in (
                (None, {"tool": "append_type", "library": "Walls", "type": "YV-01"}, "no library is open"),
                ({"Walls": {"file": self.library()}}, {"tool": "append_type", "library": "Other", "type": "YV-01"}, "no library named"),
                ({"Walls": {"file": self.library()}}, {"tool": "append_type", "library": "Walls", "type": "YV-09"}, "has no type"),
                ({"Walls": {"file": self.library(schema="IFC4")}}, {"tool": "append_type", "library": "Walls", "type": "YV-01"},
                 "a type is taken from a library of the model's schema")):
            with self.subTest(words):
                with self.assertRaises(core.ModelOpsError) as caught:
                    core.ChangeSet(model, libraries=libraries).apply([step])
                self.assertIn(words, str(caught.exception))


@unittest.skipUnless(HAS_IFCOPENSHELL, "needs IfcOpenShell")
class CopyTurnMirrorTest(unittest.TestCase):
    """copy_elements, rotate_elements, mirror_elements and lift_type (1.11.0)."""

    @staticmethod
    def house():
        """A wall W1 from (0, 0) to (6, 0) with a door 1 m wide 1 m from its start (refs new-1 and new-2) and a slab S1 (new-3)."""
        model = base_model()
        cs = core.ChangeSet(model)
        cs.apply([{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None},
                  {"tool": "create_wall", "storey": "Plan 1", "start": [0, 0], "end": [6, 0], "thickness": 0.2, "height": 3, "name": "W1"},
                  {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 1, "height": 2.1, "sill": 0, "fill": "door", "name": "D1"},
                  {"tool": "create_slab", "storey": "Plan 1", "outline": [[0, 0], [6, 0], [6, 4], [0, 4]], "thickness": 0.25, "name": "S1"}])
        return model, cs

    @staticmethod
    def axis(cs, wall):
        return [tuple(round(v, 6) for v in p) for p in core._topo_axis(wall, cs.scale)]

    @staticmethod
    def door_box(cs, wall):
        """The door's opening along the wall, from the wall's start, in metres."""
        o = wall.HasOpenings[0].RelatedOpeningElement
        box = cs.opening_box(o, wall)
        return round(box[0] * cs.scale, 6), round(box[1] * cs.scale, 6)

    def test_copy(self):
        model, cs = self.house()
        wall = cs.refs["new-1"]
        cs.apply([{"tool": "copy_elements", "ids": ["new-1"], "dx": 0, "dy": 5, "dz": None}])
        copy = cs.refs["new-4"]
        self.assertEqual(len(model.by_type("IfcWall")), 2)
        self.assertNotEqual(copy.GlobalId, wall.GlobalId)
        self.assertEqual(self.axis(cs, copy), [(0.0, 5.0), (6.0, 5.0)], "moved by dy")
        self.assertEqual(self.axis(cs, wall), [(0.0, 0.0), (6.0, 0.0)], "the original stays")
        self.assertEqual(len(model.by_type("IfcDoor")), 2, "its door with it")
        self.assertEqual(self.door_box(cs, copy), (1.0, 2.0))
        self.assertEqual(len(copy.HasOpenings[0].RelatedOpeningElement.HasFillings), 1)
        self.assertEqual(cs.container(copy).Name, "Plan 1")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        # A door copied alone stays in its wall, and must fit there.
        door = wall.HasOpenings[0].RelatedOpeningElement.HasFillings[0].RelatedBuildingElement
        cs.apply([{"tool": "copy_elements", "ids": [door.GlobalId], "dx": 3, "dy": 0, "dz": 0}])
        self.assertEqual(len(wall.HasOpenings), 2, "a second door in the same wall")
        with self.assertRaises(core.ModelOpsError) as caught:
            cs.apply([{"tool": "copy_elements", "ids": [door.GlobalId], "dx": 9, "dy": 0, "dz": 0}])
        self.assertIn("within the wall", str(caught.exception))

    def test_rotate(self):
        model, cs = self.house()
        wall, slab = cs.refs["new-1"], cs.refs["new-3"]
        cs.apply([{"tool": "rotate_elements", "ids": ["new-1", "new-3"], "angle": 90, "about": [0, 0]}])
        self.assertEqual(self.axis(cs, wall), [(0.0, 0.0), (0.0, 6.0)])
        self.assertEqual(self.door_box(cs, wall), (1.0, 2.0), "the door along with its wall")
        corners = sorted(tuple(round(v, 6) + 0.0 for v in p) for p in cs.slab_frame(slab)["outline"])
        self.assertEqual(corners, [(-4.0, 0.0), (-4.0, 6.0), (0.0, 0.0), (0.0, 6.0)])
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        with self.assertRaises(core.ModelOpsError):
            cs.apply([{"tool": "rotate_elements", "ids": ["new-1"], "angle": 360, "about": [0, 0]}])

    def test_mirror(self):
        model, cs = self.house()
        wall, slab = cs.refs["new-1"], cs.refs["new-3"]
        guid = wall.GlobalId
        # Across a line through the wall's middle at right angles: the wall stays, its door goes to the other end.
        cs.apply([{"tool": "mirror_elements", "ids": ["new-1"], "start": [3, -1], "end": [3, 5]}])
        self.assertEqual((wall.GlobalId, self.axis(cs, wall)), (guid, [(0.0, 0.0), (6.0, 0.0)]))
        self.assertEqual(self.door_box(cs, wall), (4.0, 5.0))
        # Across a line along it: it runs back from (6, 4) to (0, 4), its door 1 to 2 m from (0, 4) as before, 4 to 5 m from its start.
        cs.apply([{"tool": "mirror_elements", "ids": ["new-1", "new-3"], "start": [0, 2], "end": [6, 2]}])
        self.assertEqual(self.axis(cs, wall), [(6.0, 4.0), (0.0, 4.0)])
        self.assertEqual(self.door_box(cs, wall), (1.0, 2.0))
        corners = sorted(tuple(round(v, 6) + 0.0 for v in p) for p in cs.slab_frame(slab)["outline"])
        self.assertEqual(corners, [(0.0, 0.0), (0.0, 4.0), (6.0, 0.0), (6.0, 4.0)], "the slab onto itself")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        door = wall.HasOpenings[0].RelatedOpeningElement.HasFillings[0].RelatedBuildingElement
        with self.assertRaises(core.ModelOpsError) as caught:
            cs.apply([{"tool": "mirror_elements", "ids": [door.GlobalId], "start": [0, 2], "end": [6, 2]}])
        self.assertIn("with its wall", str(caught.exception))

    def test_lift_type(self):
        project = base_model()
        core.ChangeSet(project).apply([{"tool": "define_type", "kind": "wall", "name": "YV-02", "predefined_type": None,
                                        "layers": [{"material": "Concrete", "thickness": 0.2, "category": "concrete", "role": None}]}])
        held = project.by_type("IfcWallType")[0]
        library = base_model()
        cs = core.ChangeSet(library, libraries={"Huset": {"file": project, "name": "Huset"}})
        cs.apply([{"tool": "lift_type", "library": "Huset", "type": "YV-02"}])
        t = cs.refs["new-1"]
        self.assertEqual((t.GlobalId, t.Name), (held.GlobalId, "YV-02"))
        plib = library.by_type("IfcProjectLibrary")
        self.assertEqual(len(plib), 1, "a project library made")
        self.assertEqual([r.RelatingContext for r in t.HasContext], list(plib), "the type declared to it")
        self.assertEqual([r.RelatingContext for r in plib[0].HasContext], list(library.by_type("IfcProject")))
        self.assertEqual(list(library.by_type("IfcLibraryReference")), [], "no origin")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        with self.assertRaises(core.ModelOpsError) as caught:
            cs.apply([{"tool": "lift_type", "library": "Huset", "type": "YV-02"}])
        self.assertIn("holds", str(caught.exception))


@unittest.skipUnless(HAS_IFCOPENSHELL, "IfcOpenShell is not installed")
class FillTypeTest(unittest.TestCase):
    """edit_fill_type (1.12.0): a door's and a window's lining and panels."""

    @staticmethod
    def house(schema="IFC4X3_ADD2"):
        """A wall 0.3 m thick (new-2) with a door type D1 (new-1), one door at the wall's left face and one at its right, and a window
        type F1 (new-5) with one window."""
        model = base_model(schema)
        cs = core.ChangeSet(model)
        cs.apply([{"tool": "create_storeys_and_grid", "storeys": [{"name": "Plan 1", "elevation": 0}], "grid": None},
                  {"tool": "define_type", "kind": "door", "name": "D1", "layers": None, "operation": "SINGLE_SWING_LEFT", "width": 1, "height": 2.1, "lining_depth": 0.08},
                  {"tool": "create_wall", "storey": "Plan 1", "start": [0, 0], "end": [8, 0], "thickness": 0.3, "height": 3, "name": "W1"},
                  {"tool": "create_opening", "wall_id": "new-2", "offset": 1, "width": 1, "height": 2.1, "sill": 0, "fill": "door", "type": "new-1", "name": "Left"},
                  {"tool": "create_opening", "wall_id": "new-2", "offset": 3, "width": 1, "height": 2.1, "sill": 0, "fill": "door", "type": "new-1", "side": "right", "name": "Right"},
                  {"tool": "define_type", "kind": "window", "name": "F1", "layers": None, "partitioning": "SINGLE_PANEL", "width": 1.2, "height": 1.2, "lining_depth": 0.1},
                  {"tool": "create_opening", "wall_id": "new-2", "offset": 5, "width": 1.2, "height": 1.2, "sill": 0.9, "fill": "window", "type": "new-5", "name": "Window"}])
        return model, cs

    @staticmethod
    def y_of(cs, e):
        """The door's or window's y in its opening's placement, in metres."""
        return round(float(e.ObjectPlacement.RelativePlacement.Location.Coordinates[1]) * cs.scale, 6)

    def test_door(self):
        import ifcopenshell.util.element as el
        model, cs = self.house()
        t = model.by_type("IfcDoorType")[0]
        guid, body = t.GlobalId, [r for r in t.RepresentationMaps if r.MappedRepresentation.RepresentationIdentifier == "Body"][0]
        doors = {d.Name: d for d in model.by_type("IfcDoor")}
        self.assertEqual((self.y_of(cs, doors["Left"]), self.y_of(cs, doors["Right"])), (0.07, -0.07), "flush with the faces: 0.15 - 0.08")
        facts = cs.fill_type_facts(t)
        self.assertEqual((facts["kind"], facts["operation"], facts["occurrences"]), ("door", "SINGLE_SWING_LEFT", 2))
        self.assertAlmostEqual(facts["lining_depth"], 0.08)
        self.assertAlmostEqual(facts["lining_thickness"], CS.LINING)
        self.assertAlmostEqual(facts["frame_depth"], CS.PANEL)
        cs = core.ChangeSet(model)
        cs.apply([{"tool": "edit_fill_type", "type": guid, "operation": "DOUBLE_DOOR_SINGLE_SWING", "lining_depth": 0.12, "lining_thickness": 0.06, "frame_depth": 0.05}])
        t = model.by_guid(guid)
        self.assertEqual(t.OperationType, "DOUBLE_DOOR_SINGLE_SWING")
        maps = [r for r in t.RepresentationMaps if r.MappedRepresentation.RepresentationIdentifier == "Body"]
        self.assertEqual(maps, [body], "the same Body map, which the doors map")
        lining = el.get_pset(t, "Pset_DoorLiningProperties")
        self.assertAlmostEqual(lining["LiningDepth"], 0.12)
        self.assertAlmostEqual(lining["LiningThickness"], 0.06)
        self.assertEqual(len([p for p in (t.HasPropertySets or ()) if p.Name == "Pset_DoorLiningProperties"]), 1, "one lining set, not two")
        facts = cs.fill_type_facts(t)
        self.assertAlmostEqual(facts["frame_depth"], 0.05)
        self.assertEqual((facts["width"], facts["height"]), (1.0, 2.1))
        doors = {d.Name: d for d in model.by_type("IfcDoor")}
        self.assertEqual((self.y_of(cs, doors["Left"]), self.y_of(cs, doors["Right"])), (0.03, -0.03), "still flush with the faces: 0.15 - 0.12")
        self.assertEqual(len(doors), 2)
        self.assertTrue(any("follow" in n for n in cs.notes), cs.notes)
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])
        # Only what is given changes.
        cs.apply([{"tool": "edit_fill_type", "type": guid, "lining_thickness": 0.04}])
        facts = cs.fill_type_facts(model.by_guid(guid))
        self.assertEqual(facts["operation"], "DOUBLE_DOOR_SINGLE_SWING")
        self.assertAlmostEqual(facts["lining_depth"], 0.12)
        self.assertAlmostEqual(facts["lining_thickness"], 0.04)

    def test_window_ifc4(self):
        model, cs = self.house("IFC4")
        t = model.by_type("IfcWindowType")[0]
        cs = core.ChangeSet(model)
        cs.apply([{"tool": "edit_fill_type", "type": t.GlobalId, "partitioning": "DOUBLE_PANEL_VERTICAL", "lining_depth": 0.15}])
        self.assertEqual(t.PartitioningType, "DOUBLE_PANEL_VERTICAL")
        linings = [p for p in t.HasPropertySets if p.is_a("IfcWindowLiningProperties")]
        self.assertEqual(len(linings), 1, "the definition written anew")
        self.assertEqual(len(model.by_type("IfcWindowLiningProperties")), 1, "the old one removed")
        self.assertAlmostEqual(float(linings[0].LiningDepth), 0.15)
        self.assertAlmostEqual(float(linings[0].FirstMullionOffset), 0.5, msg="the mullion in the middle")
        self.assertEqual(self.y_of(cs, model.by_type("IfcWindow")[0]), 0.0, "flush: 0.15 - 0.15")
        self.assertEqual(cs.findings()[1], 0, cs.findings()[0][:5])

    def test_refused(self):
        model, cs = self.house()
        door, window = model.by_type("IfcDoorType")[0], model.by_type("IfcWindowType")[0]
        cases = [({"type": door.GlobalId, "partitioning": "SINGLE_PANEL"}, "takes operation"),
                 ({"type": window.GlobalId, "operation": "SINGLE_SWING_LEFT"}, "takes partitioning"),
                 ({"type": door.GlobalId}, "nothing to change"),
                 ({"type": door.GlobalId, "lining_depth": 0.1, "width": 1.2, "height": 2.1}, "its size from"),
                 ({"type": door.GlobalId, "frame_depth": 0.2, "lining_depth": 0.1}, "frame_depth"),
                 ({"type": door.GlobalId, "lining_thickness": 0.6}, "lining_thickness"),
                 ({"type": model.by_type("IfcWall")[0].GlobalId, "lining_depth": 0.1}, "door or window type")]
        for args, words in cases:
            with self.assertRaises(core.ModelOpsError, msg=str(args)) as caught:
                core.ChangeSet(model).apply([dict(args, tool="edit_fill_type")])
            self.assertIn(words, str(caught.exception))

    def test_type_without_doors(self):
        """A type defined in another change set without occurrences takes its size from width and height."""
        model, cs = self.house()
        cs = core.ChangeSet(model)
        cs.apply([{"tool": "define_type", "kind": "door", "name": "D2", "layers": None, "operation": "SINGLE_SWING_RIGHT", "width": 0.9, "height": 2.1}])
        guid = cs.refs["new-1"].GlobalId
        with self.assertRaises(core.ModelOpsError) as caught:
            core.ChangeSet(model).apply([{"tool": "edit_fill_type", "type": guid, "lining_depth": 0.1}])
        self.assertIn("give width and height", str(caught.exception))
        cs = core.ChangeSet(model)
        cs.apply([{"tool": "edit_fill_type", "type": guid, "lining_depth": 0.1, "width": 0.9, "height": 2.1}])
        self.assertAlmostEqual(cs.fill_type_facts(model.by_guid(guid))["lining_depth"], 0.1)


def _is_guard(e):
    return core._ifc_is_guard(e)


if __name__ == "__main__":
    unittest.main()
