# SPDX-License-Identifier: AGPL-3.0-or-later
"""The conformance cases (conformance/*.json): check their form against the catalogue, apply their steps with the core and compare
the facts, or write the facts anew after a change to the core that is meant to change them.

Usage, from the repository's root:

    python -I tools/conformance.py            check every case; apply it too when IfcOpenShell is installed
    python -I tools/conformance.py --write    apply every case and write the facts it gives into the case

Prints each problem and exits 1, or exits 0 when every case holds. The form of a case is in conformance/README.md. Checking the
form needs the standard library alone; applying a case needs IfcOpenShell.
"""

import importlib.util
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "conformance"
CASE_KEYS = ("form", "catalogue", "name", "title", "description", "base", "calls", "steps", "made_with", "facts")
REF = re.compile(r"^new-([1-9][0-9]*)$")
# The arguments of an operation that name an element or a type of the model (by GlobalId, STEP id or ref).
NAMING = ("id", "ids", "type", "wall_id", "part_of", "host")
# How far two numbers of the facts may lie apart: the facts round to thousandths, and two versions of IfcOpenShell may round a
# value that lies on the boundary to either side.
TOLERANCE = 0.0015


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def catalogue():
    checker = _module("check_catalogue", ROOT / "tools" / "check_catalogue.py")
    return checker, checker.load(ROOT / "model-ops.json")


def cases():
    """The cases by file name, in order."""
    return [(path.name, json.loads(path.read_text(encoding="utf-8"))) for path in sorted(CASES.glob("*.json"))]


def named(step):
    """The refs (new-N) a step's arguments name."""
    out = []
    for key in NAMING:
        value = step.get(key)
        for v in value if isinstance(value, list) else [value]:
            if isinstance(v, str) and REF.match(v):
                out.append(v)
    return out


def check(case, checker, cat):
    """The problems of a case's form: its keys, its steps and calls against the catalogue's schemas, and refs named before they
    are given."""
    out = []
    missing = [k for k in CASE_KEYS if k not in case]
    if missing:
        return ["missing " + ", ".join(missing)]
    cid = case.get("changeset_id")
    if cid is not None and (not isinstance(cid, str) or not cid.strip() or len(cid) > 200):
        out.append("changeset_id must be a text of 1 to 200 characters")
    if case["form"] != cat["form"]:
        out.append("form %r is not the catalogue's %r" % (case["form"], cat["form"]))
    ops = {op["name"]: op for op in cat["operations"]}
    steps, calls = case["steps"], case["calls"]
    if len(steps) != len(calls):
        out.append("%d calls for %d steps" % (len(calls), len(steps)))
    limit = cat["limits"]["max_steps"]["value"]
    if len(steps) > limit:
        out.append("%d steps, more than max_steps %d" % (len(steps), limit))
    refs = 0
    for i, step in enumerate(steps, 1):
        op = ops.get(step.get("tool"))
        if op is None:
            out.append("step %d: no operation %r in the catalogue" % (i, step.get("tool")))
            continue
        out += ["step %d (%s) %s" % (i, op["name"], p) for p in checker.validate(op["operation"], step)]
        for r in named(step):
            if int(REF.match(r).group(1)) > refs:
                out.append("step %d (%s) names %s before a step gives it" % (i, op["name"], r))
        refs += 1 if op["ref"] == "one" else len(step.get("rooms") or []) if op["ref"] == "per_item" else 0
        if i <= len(calls):
            name, args = calls[i - 1]
            if name != op["name"]:
                out.append("call %d is %s, its step %s" % (i, name, op["name"]))
            else:
                out += ["call %d (%s) %s" % (i, name, p) for p in checker.validate(op["tool"], args)]
    return out


def apply(case):
    """The facts the core gives for a case's steps on its base, with the GlobalIds derived when the case has a change set id."""
    sys.path.insert(0, str(ROOT))
    import ifc_model_ops as core
    model = core.new_model(**case["base"])
    cs = core.ChangeSet(model, changeset_id=case.get("changeset_id"))
    cs.apply(case["steps"])
    findings, errors = cs.findings()
    if errors:
        raise core.ModelOpsError("the schema check finds %d errors: %s" % (errors, findings[:3]))
    got = core.facts(model)
    if case.get("changeset_id") is not None:
        got["global_ids"] = cs.global_ids()
    return got


def compare(expected, got, where="facts"):
    """The differences between two facts, as 'where: expected, got' texts; numbers within TOLERANCE are equal."""
    def number(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if number(expected) and number(got):
        return [] if math.isclose(expected, got, abs_tol=TOLERANCE) else ["%s: %s, got %s" % (where, expected, got)]
    if isinstance(expected, dict) and isinstance(got, dict):
        out = []
        for key in sorted(set(expected) | set(got)):
            if key not in got:
                out.append("%s.%s: missing" % (where, key))
            elif key not in expected:
                out.append("%s.%s: not expected (%s)" % (where, key, json.dumps(got[key], ensure_ascii=False)[:200]))
            else:
                out += compare(expected[key], got[key], "%s.%s" % (where, key))
        return out
    if isinstance(expected, list) and isinstance(got, list):
        if len(expected) != len(got):
            return ["%s: %d items, got %d" % (where, len(expected), len(got))]
        return [d for i, (a, b) in enumerate(zip(expected, got)) for d in compare(a, b, "%s[%d]" % (where, i))]
    same = expected == got and isinstance(expected, bool) == isinstance(got, bool)
    return [] if same else ["%s: %s, got %s" % (where, json.dumps(expected, ensure_ascii=False), json.dumps(got, ensure_ascii=False))]


def made_with():
    import ifcopenshell
    sys.path.insert(0, str(ROOT))
    import ifc_model_ops as core
    return {"core": core.__version__, "ifcopenshell": ifcopenshell.version, "python": "%d.%d" % sys.version_info[:2]}


def main(argv):
    write = "--write" in argv
    checker, cat = catalogue()
    applies = importlib.util.find_spec("ifcopenshell") is not None
    if write and not applies:
        print("--write needs IfcOpenShell")
        return 1
    problems = 0
    for name, case in cases():
        found = check(case, checker, cat)
        if applies and not found:
            got = apply(case)
            if write:
                case["facts"], case["made_with"] = got, made_with()
                (CASES / name).write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
                print("%s: facts written" % name)
            else:
                found = compare(case["facts"], got)
                written = (case.get("made_with") or {}).get("core")
                if written != made_with()["core"]:
                    found.append("facts written with core %s, not this core's %s: run with --write" % (written, made_with()["core"]))
        for p in found:
            print("%s: %s" % (name, p))
        problems += len(found)
        if not found and not write:
            print("%s: %s" % (name, "holds" if applies else "form holds (IfcOpenShell not installed: not applied)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
