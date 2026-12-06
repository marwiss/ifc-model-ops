# ifc-model-ops

One catalogue of operations for building and changing IFC models, and one Python core that carries them out with IfcOpenShell,
for every program that models through them: buttons and the mouse, code and AI, in the browser and on a server.

- **The catalogue** (`model-ops.json`, form `dataspatium-tools/1`) names each operation with its version, its effect (reads,
  creates, changes, deletes or touches the project), the JSON schema of its arguments, its result, its errors and examples. It only
  grows: new operations and fields are added, nothing is changed.
- **The core** is a Python module without files or network: it takes a model and steps and gives back results and findings. It
  writes IFC the way the standard prescribes (IfcClassificationReference for classification, IfcRelDefinesByType for types,
  IfcMaterialLayerSetUsage for layers, Pset_*Common.Status for status, IfcMapConversion for georeferencing) and never in a
  property set of its own when IFC has a place for the thing.
- **New GlobalIds are derived**, not drawn at random: the same step of the same change set gives the same GlobalId wherever it
  runs, so a preview, a replayed recipe and a server agree.
- **Conformance cases** (a base model, steps and the facts expected) keep every copy of the core in step, across IfcOpenShell
  versions.

## Status

- **The catalogue** is `model-ops.json`, version 1.11.0, with the 16 operations of `dataspatium-tools/1` as
  [Dataspatium](https://github.com/marwiss/Dataspatium), the browser client, and [Dataregium](https://github.com/marwiss/Dataregium),
  the OpenCDE server, applied them when it began, `set_material` since 1.1.0, `remove_classification` since 1.2.0 `set_classification`'s `parents` since 1.3.0, its `materials` since 1.4.0, `set_document` since 1.5.0, `append_type`, `update_type`, `change_type` and `purge_unused` since 1.6.0, `rotate_elements`, `mirror_elements`, `copy_elements` and `lift_type` since 1.7.0, `edit_fill_type` since 1.8.0, `create_element`'s IfcRamp and `ramp` since 1.9.0, `set_group` since 1.15.0, and `set_approval` since 1.17.0. Each operation has the schema of the operation in a change set, the schema of the AI tool's
  arguments beside it, the limits and value lists it is checked against, and examples made by running the client's own code.
- **The core** is `ifc_model_ops.py`: the change set (`ChangeSet`), the topology of the walls (`topology`) and the guard of the
  STEP ids, moved here from Dataspatium's `python/dataspatium.py`. It checks the catalogue's limits itself, so a client that skips
  the validator is held to them too. Dataspatium runs it in the browser (IfcOpenShell 0.9.1 in Pyodide), and Dataregium has a copy
  taken earlier (IfcOpenShell 0.9.0.post1).
- **The conformance cases** are in `conformance/`: a base model, steps and the facts expected, which every copy of the core must
  give on any version of IfcOpenShell. The first is Provhuset, the reference house: two storeys, typed walls, slabs, a gable roof,
  doors, windows, rooms, classification in two systems and a map conversion. The core makes the base (`new_model`) and the facts (`facts`).
- **Derived GlobalIds:** a change set with an id (`ChangeSet(model, changeset_id=…)`) gives each new GlobalId from the id, the
  step and the GlobalId's number in the step, so that the preview, a replay and the server give an element the same GlobalId; one
  the model holds already is refused. The formula is in `conformance/README.md` and is proposed to Dataregium as its ADR 0036.
- **What each step did in IFC** (1.3.0): `ChangeSet.step_log` holds one record per step, and one for the work after the steps
  (step 0): the rooted classes it made (objects, types, relationships, property sets) and the resources (geometry, placements,
  values), with counts, and the STEP ids of the elements it created, changed and deleted. A client shows it beside each step, so
  that a person can see the model being written the standard's way.
- **An owner history per change set** (1.4.0): with `ChangeSet(model, history={"application": {...}, "time": …})` what the change
  set made shares one IfcOwnerHistory ADDED, and each element it changed gets a MODIFIED copy of the history it had, with the
  creation date kept. The owning user names no person (the person "user" of the application's developer), so no personal data
  comes into the model. Without `history` nothing changes. Since 1.4.1 a file that has the application in another version keeps
  it, and the new one is identified with its version too, since IFC makes the application's identifier unique.
- **A material's facts** (1.5.0, catalogue 1.1.0): `set_material` gives the model's material of a name its category
  (IfcMaterial.Category), its density (Pset_MaterialCommon.MassDensity) and the entry of a library it stands for, such as a
  building product of a climate database: an IfcLibraryReference related to the material through an
  IfcExternalReferenceRelationship, which replaces the material's earlier reference of the same library. IFC 4.3 discourages
  IfcLibraryInformation for an address that names the version, so it is written there only when the address does not; IFC4 always
  writes it. The facts of the conformance cases name the materials with their category, properties and references.
- **Taking a class off** (1.6.0, catalogue 1.2.0): `remove_classification` takes a class of a named system off elements or
  types: the class with the code, else the class of the name, else every class of the system. Only what the element itself is
  associated with goes; a class its type gives stays with the type, which a note names. A relationship left without objects is
  removed, and so is a class nothing else has; the system stays, as the project's.
- **The spatial structure kept whole** (1.6.1): a class goes on elements, types and the spatial structure (the site, the building,
  the storeys and the spaces, as Praxi wants), never on a resource such as a material, and `assign` gives the spatial structure
  neither a storey nor a material and a type no storey, so no step can contain a storey in a storey.
- **A class in its hierarchy** (1.7.0, catalogue 1.3.0): `set_classification` takes `parents`, the classes above the class from the
  top of the system down, and hangs the class under them (IfcClassificationReference.ReferencedSource), each parent found by its code
  or made; taking a class off takes the classes above it that nothing else uses. IFC2X3 hangs references only under the system.
  The facts name each class that hangs under another (`class_parents`).
- **Installable** (1.7.1): `pyproject.toml` makes the repository a package, `ifc-model-ops`, with the module and the catalogue
  (installed as `ifc_model_ops.json` beside the module), which `ifc_model_ops.catalogue()` reads. It has no dependencies: install
  IfcOpenShell yourself (the core is tested with 0.9.0.post1 and 0.9.1). Lock a tag, for example with uv:

      uv add "ifc-model-ops @ git+https://github.com/marwiss/ifc-model-ops@v1.21.0"

  or with pip: `pip install "ifc-model-ops @ git+https://github.com/marwiss/ifc-model-ops@v1.21.0"`. The licence's attribution
  (below) applies to every program that installs it.
- **A material's class** (1.8.0, catalogue 1.4.0): `set_classification` and `remove_classification` take `materials`, the names
  of the model's materials, beside `ids` or instead of them. IfcRelAssociatesClassification relates no resource, and
  IfcMaterialClassificationRelationship is deprecated since IFC4, so the class goes on every material of each name through an
  IfcExternalReferenceRelationship from the same IfcClassificationReference; taking it off removes a relationship left without
  materials and a class nothing else has. IFC2X3 has no place for a material's class, which a note says. The facts name a
  material's class among the classification's objects as `IfcMaterial <name>`.
- **A document outside the model** (1.9.0, catalogue 1.5.0): `set_document` refers elements, types or the spatial structure to a
  document that stays outside the model, such as the detailed plan an IfcSite lies in: an IfcDocumentReference with its address
  (Location), its identity in its register (Identification; ItemReference in IFC2X3), its name and description, related by an
  IfcRelAssociatesDocument. The model's reference of the same identification, else location, else name, is changed in place, and
  `remove` takes it off the elements given; a reference on nothing goes. The STEP id guard is never touched. The facts list the
  documents referred to, with what refers to them, when there are any.
- **Types from libraries** (1.10.0, catalogue 1.6.0): a library is an IFC file of types (an IfcProjectLibrary, or any model)
  that the program applying the change set opens and gives it (`ChangeSet(model, libraries={name: {file, uri, name, version,
  date}})`, or a function from a name to that); the core reads no file and no network. `append_type` copies a library's type into
  the model with its property sets, material, layers and representation maps (IfcOpenShell's `append_asset`), keeping its
  GlobalId, and writes its origin as an IfcLibraryReference (Location the library's address, Identification the type's GlobalId)
  related by an IfcRelAssociatesLibrary; owner histories, people and organisations of the library are not copied. `update_type`
  makes the model's type as the library's of the same GlobalId is now, in place: attributes, property sets and material, the
  occurrences' layer set usages moved to the new layers with their offset kept in proportion, and walls and slabs made anew to the
  new thickness; representation maps are kept, which a note says. `change_type` gives occurrences another type of their class
  (walls and slabs through `edit_element`; doors and windows, whose shape is their type's, are refused). `purge_unused`, with
  `confirm`, removes types without occurrences that no library declares, then material sets, materials and profiles nothing uses.
- **Turning, mirroring and copying, and lifting a type** (1.11.0, catalogue 1.7.0): `rotate_elements` turns elements about a
  vertical line, as `transform_elements` moves them, with what goes along, the joins made anew and the spaces fitted.
  `mirror_elements` mirrors them in place across a line: a wall then runs from the mirror image of its end to that of its start,
  so that its layers lie on the mirrored side, with its openings where their mirror images lie; slabs and spaces get their
  outlines mirrored, and any other element is turned to lie as its mirror image would, with a note, since its shape is not
  mirrored (doors and windows keep their types). `copy_elements` copies elements with new GlobalIds (IfcOpenShell's
  `copy_class` with a copy of the shape): a wall with its openings, doors and windows, a whole with its parts, a door with its
  opening in the same wall; each element given gets a ref to its copy, and the connections are made anew. `lift_type` copies a
  type of another model into a library of types, keeping its GlobalId, declared to the library's IfcProjectLibrary and without
  an origin, so that the model it came from can take later versions of it with `update_type`.
- **A door's and a window's lining and panels** (1.12.0, catalogue 1.8.0): `edit_fill_type` changes a door type's operation or a
  window type's partitioning, the lining's depth and thickness and the panels' or frames' depth in place, keeping its GlobalId. The
  type's geometry is made anew in its Body representation map, so the doors and windows that map it change with it, its lining and
  panel properties are written anew (the standard sets in IFC 4.3), and the doors and windows stay flush with their wall's face.
  `ChangeSet.fill_type_facts` reads what a client shows of them.
- **Libraries in IFC2X3** (1.12.1): `append_type` and `update_type` write a type's origin in IFC2X3's own form, an
  IfcLibraryReference with Location, ItemReference and Name listed by its IfcLibraryInformation (LibraryReference, the date an
  IfcCalendarDate), and `purge_unused` skips the material sets IFC2X3 does not have.
- **Ramps** (1.13.0, catalogue 1.9.0): `create_element` makes an IfcRamp, a straight ramp of one sloped IfcRampFlight with
  `ramp` {length, rise, width, thickness, landing}, its slope and clear width in Pset_RampFlightCommon, its volumes in
  Qto_RampFlightBaseQuantities and a landing at the top as a stair's. The core states the slope; whether it is allowed is for the
  checks.
- **Sections** (1.14.0, catalogue 1.10.0): `create_element`'s shape can be IFC's own parameterized profile, an I, L, U or T
  shape or a rectangular or round tube (`profile` i, l, u, t, rectangle_hollow or circle_hollow, with `wall`, `flange`,
  `fillet` and `section`, the designation as ProfileName). The sizes are given; the core looks up no tables. Columns, beams and
  members get their base quantities from the profile's own area and outline.
- **The profile on the type** (1.15.0, catalogue 1.11.0): `define_type` gives a column or beam type its profile as an
  IfcMaterialProfileSet (IFC4 and later), and `create_element` with `shape.profile` `type` extrudes the element from that same
  profile, with an IfcMaterialProfileSetUsage and its 'Axis'.
- **Railings along an edge** (1.16.0, catalogue 1.12.0): `create_element` makes an IfcRailing along a path of points in the
  storey's plane (`railing`: path, height, rail, spacing, panel), such as a balcony's edge, closed when the path ends on its first
  point: a top rail, posts at every point and between them, and a panel if asked for, in one body, with the path as its 'Axis',
  Pset_RailingCommon.Height and Qto_RailingBaseQuantities.Length.
- **Stairs that turn** (1.17.0, catalogue 1.13.0): `create_element`'s `stair` takes `turn` (left or right) and `first`, the risers
  before the turn, for a quarter-turn stair (QUARTER_TURN_STAIR) of two flights with a square landing between them.
- **Roofs of two pitches** (1.18.0, catalogue 1.14.0): `create_roof`'s shape can be gambrel (two sides, gable ends) or mansard
  (four sides, hipped), with a steep lower face at `lower_pitch` up to the break, `break` metres in from the eaves, and a gentler
  upper face at `pitch` above it. `edit_element` only lifts them.
- **Zones and systems** (1.19.0, catalogue 1.15.0): `set_group` groups spaces into a zone (IfcZone), such as a flat or a fire
  compartment, or elements into a system: an IfcDistributionSystem or IfcBuildingSystem by `predefined_type`, else an IfcSystem,
  serving the buildings its members stand in. A second call with the same name adds members; `remove` takes them out again.
- **A type's rectangle or circle named** (1.19.1): `define_type`'s profile names an IfcRectangleProfileDef or IfcCircleProfileDef
  by its `section`, such as L40 90x225, when one is given, as it does a section's, and by the type's name otherwise.
- **Stairs that turn back** (1.20.0, catalogue 1.16.0): `stair.angle` 180 with `turn` makes a half-turn stair (HALF_TURN_STAIR): the
  landing spans both flights, and the second flight rises from it back beside the first on its left or right.
- **Approvals** (1.21.0, catalogue 1.17.0): `set_approval` relates objects, such as the zone of a control area, to an IfcApproval
  with its status, level (such as a maturity level) and date, by an IfcRelAssociatesApproval; the approval of the identifier, or
  else of the name, is changed in place, and `remove` takes objects out of it again. No person is written. A refused `set_group`
  no longer leaves its new group behind.
- **Next:** the AI tools, constants and the operation reference generated from the catalogue.

Check the catalogue and the core from the repository's root (Python 3.11 or later; the tests that apply operations need
IfcOpenShell and are skipped without it):

    python -I tools/check_catalogue.py
    python -I tools/conformance.py
    python -I -m unittest discover -s tests

## Licence

ifc-model-ops is licensed under the GNU Affero General Public License v3.0 or later ([LICENSE](LICENSE)), with the additional terms
below, given under section 7 of that licence. They are part of the licence of every copy and must be kept with it.

### Attribution (section 7 b)

Every work that contains ifc-model-ops or a part of it, modified or not, must show its users this attribution
([NOTICE](NOTICE)):

> Uses ifc-model-ops, https://github.com/marwiss/ifc-model-ops, licensed under AGPL-3.0-or-later.

- The link must be one that the user can follow or copy.
- The attribution must be shown where the users of the work read about it: in an About or credits view, on a licence page, in the
  Appropriate Legal Notices of an interactive user interface (section 0 of the licence), or, for a command-line program, in the
  output of its version or help option. A notice only in source code, in a repository or in files that the users do not see is not
  enough.
- A modified version also says that it is modified.

### Dataspatium

The copyright holder also lets [Dataspatium](https://github.com/marwiss/Dataspatium) use its copy of ifc-model-ops under
Dataspatium's own licence. The attribution above applies to Dataspatium as well.

IfcOpenShell, which the core uses, is a separate library under the LGPL-3.0 and is not part of this repository.
