# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check model-ops.json, the catalogue of operations: its structure, and every example against its schemas.

Usage, from the repository's root: python -I tools/check_catalogue.py [catalogue]
Prints each problem and exits 1, or exits 0 when the catalogue is clean. Python 3.11 or later, standard library only.
"""

import json
import math
import re
import sys
from pathlib import Path

CATALOGUE = Path(__file__).resolve().parent.parent / "model-ops.json"

TOP = ("catalogue", "form", "ifcopenshell", "conventions", "limits", "enums", "operations", "tools")
CONVENTIONS = ("length", "angle", "coordinates", "ids", "guid_pattern", "ref_pattern", "additive", "examples")
LIMIT = ("value", "unit", "applies", "where")
ENUM = ("values", "where")
OPERATION = ("name", "since", "effect", "ref", "server", "summary", "description", "operation", "tool", "limits", "examples")
EXAMPLE = ("tool", "operation")
TOOL = ("name", "summary", "description", "tool")
UNITS = ("m", "deg", "count", "characters")
APPLIES = ("validator", "core", "both")
EFFECTS = ("create", "change", "delete", "project")
REFS = ("one", "per_item", "none")
SEMVER = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
SNAKE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
TYPES = ("object", "array", "string", "number", "integer", "boolean", "null")
# The JSON Schema keywords the catalogue may use (validate() knows them all), and the annotations it may carry.
KEYWORDS = ("type", "const", "enum", "properties", "required", "additionalProperties", "items", "minItems", "maxItems",
            "minimum", "maximum", "exclusiveMinimum", "maxLength", "pattern", "minProperties", "propertyNames")
ANNOTATIONS = ("description", "x-enum")


def load(path):
    """The catalogue at path; a ValueError for a duplicate key or a number JSON does not have (NaN, Infinity)."""
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError("duplicate key %r" % key)
            out[key] = value
        return out

    def constant(name):
        raise ValueError("%s is not JSON" % name)
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=pairs, parse_constant=constant)


# ---- a validator for the keywords of KEYWORDS (draft 2020-12 semantics) ----------------------------------------------

def kind(value):
    """The JSON type of a value: null, boolean, number, string, array or object (None for anything else)."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return None


def is_type(value, name):
    """Whether a value is of a JSON Schema type; an integer is a number without a fraction (2.0 too), never a boolean."""
    if name == "integer":
        return kind(value) == "number" and (isinstance(value, int) or (math.isfinite(value) and float(value).is_integer()))
    return kind(value) == name


def same(a, b):
    """Equality as JSON sees it: true is not 1, and 1 is 1.0."""
    if kind(a) != kind(b):
        return False
    if kind(a) == "array":
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if kind(a) == "object":
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return a == b


def ecma(pattern):
    """A JSON Schema (ECMA-262) pattern for Python's re: '$' outside a class is the end of the text, never before a last newline."""
    out, i, in_class = [], 0, False
    while i < len(pattern):
        c = pattern[i]
        if c == "\\":
            out.append(pattern[i:i + 2])
            i += 2
            continue
        if in_class:
            in_class = c != "]"
        elif c == "[":
            in_class = True
        elif c == "$":
            c = r"\Z"
        out.append(c)
        i += 1
    return re.compile("".join(out))


def validate(schema, value, where="$"):
    """The problems of a value against a schema, as 'where: what' texts; empty when it is valid."""
    out = []
    types = schema.get("type")
    if types is not None:
        types = [types] if isinstance(types, str) else types
        if not any(is_type(value, t) for t in types):
            return ["%s: %s is not %s" % (where, kind(value), " or ".join(types))]
    if "const" in schema and not same(value, schema["const"]):
        out.append("%s: is not %s" % (where, json.dumps(schema["const"])))
    if "enum" in schema and not any(same(value, v) for v in schema["enum"]):
        out.append("%s: %s is not one of the enum's values" % (where, json.dumps(value, ensure_ascii=False)))
    if kind(value) == "number":
        if "minimum" in schema and value < schema["minimum"]:
            out.append("%s: %s is less than %s" % (where, value, schema["minimum"]))
        if "maximum" in schema and value > schema["maximum"]:
            out.append("%s: %s is more than %s" % (where, value, schema["maximum"]))
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            out.append("%s: %s is not more than %s" % (where, value, schema["exclusiveMinimum"]))
    if kind(value) == "string":
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            out.append("%s: longer than %d characters" % (where, schema["maxLength"]))
        if "pattern" in schema and not ecma(schema["pattern"]).search(value):
            out.append("%s: does not match %s" % (where, schema["pattern"]))
    if kind(value) == "array":
        if "minItems" in schema and len(value) < schema["minItems"]:
            out.append("%s: fewer than %d items" % (where, schema["minItems"]))
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            out.append("%s: more than %d items" % (where, schema["maxItems"]))
        if "items" in schema:
            for i, item in enumerate(value):
                out += validate(schema["items"], item, "%s[%d]" % (where, i))
    if kind(value) == "object":
        props = schema.get("properties", {})
        for key in schema.get("required", ()):
            if key not in value:
                out.append("%s: %s is required" % (where, key))
        if "minProperties" in schema and len(value) < schema["minProperties"]:
            out.append("%s: fewer than %d properties" % (where, schema["minProperties"]))
        extra = schema.get("additionalProperties", True)
        for key, item in value.items():
            if "propertyNames" in schema:
                out += ["%s: name %s" % (where, p.split(": ", 1)[1]) for p in validate(schema["propertyNames"], key, where)]
            if key in props:
                out += validate(props[key], item, "%s.%s" % (where, key))
            elif extra is False:
                out.append("%s: %s is not a field of it" % (where, key))
            elif isinstance(extra, dict):
                out += validate(extra, item, "%s.%s" % (where, key))
    return out


# ---- the catalogue's structure ---------------------------------------------------------------------------------------

def keys(obj, expected, where):
    """Problems unless obj is an object with exactly the expected keys in that order."""
    if not isinstance(obj, dict):
        return ["%s: must be an object" % where]
    if tuple(obj) == tuple(expected):
        return []
    missing = [k for k in expected if k not in obj]
    extra = [k for k in obj if k not in expected]
    if missing or extra:
        said = (["missing " + ", ".join(missing)] if missing else []) + (["unknown " + ", ".join(extra)] if extra else [])
        return ["%s: %s" % (where, "; ".join(said))]
    return ["%s: keys must come in the order %s" % (where, ", ".join(expected))]


def text(value, where, one_line=False):
    """Problems unless value is a text that is not blank (and, with one_line, has no line break)."""
    if not isinstance(value, str) or not value.strip():
        return ["%s: must be a non-empty text" % where]
    return ["%s: must be one line" % where] if one_line and "\n" in value else []


def check_schema(schema, where, enums):
    """Problems of a schema itself: only KEYWORDS and ANNOTATIONS, known types, patterns that compile, and an x-enum that names an
    enum of the catalogue whose values (with null where the field may be null) are the schema's enum."""
    if not isinstance(schema, dict):
        return ["%s: a schema must be an object" % where]
    out = ["%s: unsupported keyword %s" % (where, k) for k in schema if k not in KEYWORDS + ANNOTATIONS]
    types = schema.get("type", [])
    for t in types if isinstance(types, list) else [types]:
        if not isinstance(t, str) or t not in TYPES:
            out.append("%s: unknown type %r" % (where, t))
    if "pattern" in schema:
        try:
            ecma(schema["pattern"])
        except (re.error, TypeError) as exc:
            out.append("%s: pattern does not compile (%s)" % (where, exc))
    if "x-enum" in schema:
        named = enums.get(schema["x-enum"]) if isinstance(enums.get(schema["x-enum"]), dict) else None
        if named is None:
            out.append("%s: x-enum %r is not an enum of the catalogue" % (where, schema["x-enum"]))
        elif not same([v for v in schema.get("enum", []) if v is not None], named.get("values")):
            out.append("%s: enum differs from the catalogue's enum %s" % (where, schema["x-enum"]))
    props = schema.get("properties") or {}
    out += ["%s: requires %s, which is not among its properties" % (where, k) for k in schema.get("required", ()) if props and k not in props]
    for name, sub in props.items():
        out += check_schema(sub, "%s.%s" % (where, name), enums)
    for key in ("items", "propertyNames") + (("additionalProperties",) if isinstance(schema.get("additionalProperties"), dict) else ()):
        if key in schema:
            out += check_schema(schema[key], "%s/%s" % (where, key), enums)
    return out


def check_operation(op, i, limits, enums):
    where = "operations[%d]" % i
    out = keys(op, OPERATION, where)
    if out:
        return out
    name = op["name"]
    where = "operation %s" % name
    if not isinstance(name, str) or not SNAKE.match(name):
        out.append("%s: name must be snake_case" % where)
    if not isinstance(op["since"], str) or not SEMVER.match(op["since"]):
        out.append("%s: since must be a version such as 1.0.0" % where)
    if op["effect"] not in EFFECTS:
        out.append("%s: effect must be one of %s" % (where, ", ".join(EFFECTS)))
    if op["ref"] not in REFS:
        out.append("%s: ref must be one of %s" % (where, ", ".join(REFS)))
    elif op["ref"] != "none" and op["effect"] != "create":
        out.append("%s: only an operation that creates gives refs" % where)
    if not isinstance(op["server"], bool):
        out.append("%s: server must be true or false" % where)
    out += text(op["summary"], where + ": summary", one_line=True) + text(op["description"], where + ": description")
    schema = op["operation"]
    out += check_schema(schema, where + ": operation", enums)
    if isinstance(schema, dict):
        if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
            out.append("%s: operation must be of type object with additionalProperties false" % where)
        if not same((schema.get("properties") or {}).get("tool"), {"const": name}) or "tool" not in schema.get("required", ()):
            out.append('%s: operation must require tool, {"const": "%s"}' % (where, name))
    out += check_schema(op["tool"], where + ": tool", enums)
    if not isinstance(op["limits"], list) or len(set(map(str, op["limits"]))) != len(op["limits"]):
        out.append("%s: limits must be a list of names without repeats" % where)
    else:
        out += ["%s: limit %s is not in the catalogue's limits" % (where, x) for x in op["limits"] if x not in limits]
    if not isinstance(op["examples"], list) or not op["examples"]:
        return out + ["%s: needs at least one example" % where]
    for j, example in enumerate(op["examples"]):
        at = "%s: examples[%d]" % (where, j)
        bad = keys(example, EXAMPLE, at)
        if bad:
            out += bad
            continue
        out += validate(op["tool"], example["tool"], at + ".tool") if isinstance(op["tool"], dict) else []
        out += validate(schema, example["operation"], at + ".operation") if isinstance(schema, dict) else []
    return out


def check(catalogue):
    """Every problem of a catalogue (as load() gives it), as texts; empty when it is clean."""
    out = keys(catalogue, TOP, "catalogue")
    if out:
        return out
    if not isinstance(catalogue["catalogue"], str) or not SEMVER.match(catalogue["catalogue"]):
        out.append("catalogue: its version must be such as 1.0.0")
    if not isinstance(catalogue["form"], str) or not re.match(r"^[a-z][a-z0-9-]*/[1-9][0-9]*$", catalogue["form"]):
        out.append("form: must be a name and a number, such as dataspatium-tools/1")
    tested = catalogue["ifcopenshell"].get("tested") if isinstance(catalogue["ifcopenshell"], dict) else None
    out += keys(catalogue["ifcopenshell"], ("tested",), "ifcopenshell")
    if not isinstance(tested, list) or not tested or not all(isinstance(v, str) and v for v in tested):
        out.append("ifcopenshell: tested must list the versions")
    conv = catalogue["conventions"]
    out += keys(conv, CONVENTIONS, "conventions")
    if isinstance(conv, dict):
        out += [p for k in CONVENTIONS if k in conv for p in text(conv[k], "conventions." + k, one_line=True)]
        for k in ("guid_pattern", "ref_pattern"):
            try:
                ecma(str(conv.get(k)))
            except re.error:
                out.append("conventions.%s: does not compile" % k)
    limits, enums = catalogue["limits"], catalogue["enums"]
    if not isinstance(limits, dict) or not isinstance(enums, dict):
        return out + ["limits and enums must be objects"]
    for name, limit in limits.items():
        where = "limit " + name
        out += ["%s: name must be snake_case" % where] if not SNAKE.match(name) else []
        bad = keys(limit, LIMIT, where)
        if bad:
            out += bad
            continue
        if kind(limit["value"]) != "number":
            out.append("%s: value must be a number" % where)
        if limit["unit"] not in UNITS:
            out.append("%s: unit must be one of %s" % (where, ", ".join(UNITS)))
        if limit["applies"] not in APPLIES:
            out.append("%s: applies must be one of %s" % (where, ", ".join(APPLIES)))
        out += text(limit["where"], where + ": where", one_line=True)
    for name, enum in enums.items():
        where = "enum " + name
        out += ["%s: name must be snake_case" % where] if not SNAKE.match(name) else []
        bad = keys(enum, ENUM, where)
        if bad:
            out += bad
            continue
        values = enum["values"]
        if not isinstance(values, list) or not values or any(same(a, b) for i, a in enumerate(values) for b in values[:i]):
            out.append("%s: values must be a list without repeats" % where)
        out += text(enum["where"], where + ": where", one_line=True)
    ops, tools = catalogue["operations"], catalogue["tools"]
    if not isinstance(ops, list) or not ops or not isinstance(tools, list):
        return out + ["operations must be a non-empty list and tools a list"]
    for i, op in enumerate(ops):
        out += check_operation(op, i, limits, enums)
    for i, tool in enumerate(tools):
        where = "tools[%d]" % i
        bad = keys(tool, TOOL, where)
        if bad:
            out += bad
            continue
        where = "tool %s" % tool["name"]
        out += ["%s: name must be snake_case" % where] if not isinstance(tool["name"], str) or not SNAKE.match(tool["name"]) else []
        out += text(tool["summary"], where + ": summary", one_line=True) + text(tool["description"], where + ": description")
        out += check_schema(tool["tool"], where + ": tool", enums)
    names = [x.get("name") for x in ops + tools if isinstance(x, dict)]
    out += ["name %s is used twice among operations and tools" % n for n in sorted({str(n) for n in names if names.count(n) > 1})]
    return out


def main(argv):
    path = Path(argv[0]) if argv else CATALOGUE
    try:
        catalogue = load(path)
    except (OSError, ValueError) as exc:
        print("%s: %s" % (path, exc))
        return 1
    problems = check(catalogue)
    for p in problems:
        print(p)
    if problems:
        return 1
    ops = catalogue["operations"]
    print("%s: clean (operations %d, other tools %d, examples %d)" % (path.name, len(ops), len(catalogue["tools"]), sum(len(o["examples"]) for o in ops)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
