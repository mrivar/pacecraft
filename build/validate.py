"""Check the project's input files against the JSON Schemas in ../schemas/ before building.

    python3 validate.py              # config.json, data/*.json written by hand or by an agent, every snapshot
    python3 validate.py FILE...      # just these

An agent writes the snapshots (data/snapshots/*.json) from MCP calls and edits plan.json, reviews.json, races.json…;
this catches a missing key or a wrong type before it turns into a broken page. Files with no schema (generated ones,
a plugin's own snapshots) are skipped. Stdlib only: a validator for the subset of JSON Schema the schemas use (type,
required, properties, additionalProperties, propertyNames, items, prefixItems, min/maxItems, enum, pattern, minimum,
maximum, anyOf). Exit code 1 when anything fails; a ⚠ is a hint (a plan phase without load targets) and fails nothing. Works on SPORTS_ROOT (or this engine's project folder).
"""

import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from config import ROOT, SPORTS  # noqa: E402
import snapshots  # noqa: E402
from phases import Phases  # noqa: E402

SCHEMAS = Path(__file__).resolve().parent.parent / "schemas"
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}

# valid, but leaving something open the pages then fill with a default: said, never a failure
WARNINGS = {"plan": lambda doc: Phases(doc).warnings()}


def is_type(x, t):
    if t == "integer":
        return isinstance(x, int) and not isinstance(x, bool)
    if t == "number":
        return isinstance(x, (int, float)) and not isinstance(x, bool)
    return isinstance(x, TYPES[t])


def check(x, sc, path, errs):
    """Append 'path: problem' for every way x fails schema sc."""
    if "anyOf" in sc:
        if not any(not check(x, sub, path, []) for sub in sc["anyOf"]):
            errs.append(f"{path}: matches none of the allowed forms")
        return errs
    if "type" in sc:
        types = sc["type"] if isinstance(sc["type"], list) else [sc["type"]]
        if not any(is_type(x, t) for t in types):
            errs.append(f"{path}: expected {' or '.join(types)}, got {type(x).__name__}")
            return errs
    if "enum" in sc and x not in sc["enum"]:
        errs.append(f"{path}: {x!r} is not one of {sc['enum']}")
    if isinstance(x, str) and "pattern" in sc and not re.search(sc["pattern"], x):
        errs.append(f"{path}: {x!r} doesn't look like {sc['pattern']}")
    if is_type(x, "number"):
        if "minimum" in sc and x < sc["minimum"]:
            errs.append(f"{path}: {x} is below {sc['minimum']}")
        if "maximum" in sc and x > sc["maximum"]:
            errs.append(f"{path}: {x} is above {sc['maximum']}")
    if isinstance(x, dict):
        for k in sc.get("required", []):
            if k not in x:
                errs.append(f"{path}: missing {k!r}")
        props = sc.get("properties", {})
        for k, v in x.items():
            if "propertyNames" in sc:
                check(k, sc["propertyNames"], f"{path}.{k} (key)", errs)
            if k in props:
                check(v, props[k], f"{path}.{k}", errs)
            elif sc.get("additionalProperties") is False:
                errs.append(f"{path}: unexpected key {k!r}")
            elif isinstance(sc.get("additionalProperties"), dict):
                check(v, sc["additionalProperties"], f"{path}.{k}", errs)
    if isinstance(x, list):
        if len(x) < sc.get("minItems", 0):
            errs.append(f"{path}: needs at least {sc['minItems']} items")
        if "maxItems" in sc and len(x) > sc["maxItems"]:
            errs.append(f"{path}: at most {sc['maxItems']} items")
        prefix = sc.get("prefixItems", [])
        for i, v in enumerate(x):
            if i < len(prefix):
                check(v, prefix[i], f"{path}[{i}]", errs)
            elif "items" in sc:
                check(v, sc["items"], f"{path}[{i}]", errs)
    return errs


def schema_for(f: Path):
    """The schema name for a project file, or None when it has none."""
    if f.name == "config.json" and f.parent == ROOT:
        return "config"
    if f.parent.name == "snapshots":
        if name := snapshots.schema_of(f.name):  # the kinds and their older names: snapshots.py
            return name
        if any(f.name.startswith(s + "_") for s in SPORTS.get("day_logs", {}).get("sports", [])):
            return "snapshot.day_log"
        return None
    if f.parent.name == "progressions":  # skill ladders (examples/plugins/skill_progression.py)
        return "progression"
    return f.stem if (SCHEMAS / f.name).exists() and f.parent.name == "data" else None


def main():
    files = [Path(a).resolve() for a in sys.argv[1:]] or (
        [ROOT / "config.json"] + sorted((ROOT / "data").glob("*.json")) + sorted((ROOT / "data" / "snapshots").glob("*.json"))
        + sorted((ROOT / "data" / "progressions").glob("*.json")))
    n_ok = n_skip = 0
    failed, notes = [], []
    for f in files:
        name = schema_for(f)
        if not name:
            n_skip += 1
            continue
        try:
            doc = json.loads(f.read_text())
        except json.JSONDecodeError as e:
            failed.append((f, [f"not valid JSON: {e}"]))
            continue
        errs = check(doc, json.loads((SCHEMAS / f"{name}.json").read_text()), f.name, [])
        if errs:
            failed.append((f, errs))
        else:
            n_ok += 1
            notes += [(f, w) for w in WARNINGS.get(name, lambda _: [])(doc)]
    for f, errs in failed:
        print(f"✗ {f.relative_to(ROOT) if f.is_relative_to(ROOT) else f}")
        for e in errs[:10]:
            print(f"    {e}")
        if len(errs) > 10:
            print(f"    … {len(errs) - 10} more")
    for f, w in notes:
        print(f"⚠ {f.name}: {w}")
    print(f"{n_ok} valid, {len(failed)} invalid, {n_skip} without a schema")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
