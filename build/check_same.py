"""Regression check: are the generated pages and data the same as a reference?

After a change to the engine, rebuild (metrics.py, build.py) and compare with what the pages were before:

    python3 check_same.py --against <git commit>    # the outputs committed there (only if no data refresh came between)
    python3 check_same.py --save <folder>           # keep the current outputs as a reference, before changing anything
    python3 check_same.py --against <folder>        # compare with a saved reference

Per page: the body must be identical, the chart data (DATA) equal as JSON, and the page script equal as a set of
lines (plugins append their chart code at the end, so its order may change). Data files in data/ are compared as
JSON with their "generated" timestamp left out; assets byte for byte. Differences are listed; exit code 1 if any.
Works on SPORTS_ROOT (or this engine's project folder).
"""

import argparse
import collections
import difflib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
from config import ROOT  # noqa: E402

OUTPUTS = ("*.html", "assets/*.css", "assets/*.js", "data/*.json")


def page_parts(text):
    head, rest = text.split("<script>const DATA=", 1)
    data, rest = rest.split(";</script>", 1)
    script = rest.split('<script src="assets/lib.js"></script>\n<script>', 1)[1].split('</script>\n<script src="assets/page.js">', 1)[0]
    return head, json.loads(data), collections.Counter(line.strip() for line in script.splitlines() if line.strip())


def data_doc(text):
    doc = json.loads(text)
    if isinstance(doc, dict):
        doc.pop("generated", None)
    return doc


def compare(ref: Path, cur: Path) -> int:
    bad = 0
    for pattern in OUTPUTS:
        for f in sorted(ref.glob(pattern)):
            rel = f.relative_to(ref)
            g = cur / rel
            if not g.exists():
                print(f"MISSING {rel}")
                bad += 1
                continue
            a, b = f.read_text(), g.read_text()
            if f.suffix == ".html" and "<script>const DATA=" in a:
                for name, x, y in zip(("body", "DATA", "script"), page_parts(a), page_parts(b)):
                    if x == y:
                        continue
                    bad += 1
                    print(f"DIFF {rel} {name}")
                    if name == "body":
                        diff = difflib.unified_diff(x.replace("><", ">\n<").splitlines(), y.replace("><", ">\n<").splitlines(), lineterm="", n=0)
                        for line in [d for d in diff if d[:1] in "+-" and d[:3] not in ("+++", "---")][:12]:
                            print("   ", line[:200])
                    elif name == "DATA":
                        print("    keys differing:", sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k)))
                    else:
                        print("    lines only before:", list((x - y))[:3], "\n    lines only now:", list((y - x))[:3])
            elif f.suffix == ".json":
                if data_doc(a) != data_doc(b):
                    bad += 1
                    x, y = data_doc(a), data_doc(b)
                    keys = sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k)) if isinstance(x, dict) and isinstance(y, dict) else []
                    print(f"DIFF {rel}", f"keys: {keys}" if keys else "")
            elif a != b:
                bad += 1
                print(f"DIFF {rel}")
    print(f"{bad} difference(s)")
    return bad


def from_git(commit: str, dest: Path):
    """The outputs as committed in <commit>, for the project folder (relative to the git top level)."""
    top = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, text=True).strip())
    prefix = ROOT.resolve().relative_to(top).as_posix()
    files = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", commit, prefix + "/"], cwd=top, text=True).split("\n")
    for name in files:
        rel = Path(name).relative_to(prefix) if name else None
        if rel and any(rel.match(p) for p in OUTPUTS):
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            (dest / rel).write_bytes(subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=top))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--save", metavar="FOLDER", help="copy the current outputs there")
    g.add_argument("--against", metavar="COMMIT_OR_FOLDER", help="compare the current outputs with these")
    args = ap.parse_args()
    if args.save:
        dest = Path(args.save)
        for pattern in OUTPUTS:
            for f in ROOT.glob(pattern):
                (dest / f.relative_to(ROOT)).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest / f.relative_to(ROOT))
        print(f"saved the outputs of {ROOT} to {dest}")
        return
    ref = Path(args.against)
    if ref.is_dir():
        sys.exit(1 if compare(ref, ROOT) else 0)
    with tempfile.TemporaryDirectory() as tmp:
        from_git(args.against, Path(tmp))
        sys.exit(1 if compare(Path(tmp), ROOT) else 0)


if __name__ == "__main__":
    main()
