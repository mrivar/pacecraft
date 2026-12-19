"""Everything after the agent's MCP pulls, in one command:

    python3 refresh.py                   # validate → script connectors → extra steps → extract → metrics → build
    python3 refresh.py --against REF     # then compare the outputs with a reference (check_same.py)
    python3 refresh.py --rebuild         # no pulls: validate → metrics → build (after a settings change, serve.py)

Only agent connectors (the Strava and COROS MCPs) need an agent: it follows their steps first
(`python3 connectors.py plan` lists them), writing snapshots into data/snapshots/ (formats in ../schemas/), then runs
this. Steps:
1. validate.py: every input file against its schema; stops here if one is broken. Without a Strava archive,
   import_files.py then turns activity-files/ into the archive's table (docs/integrations.md).
2. The script connectors in config.json → sources (build/sources/: Hevy, intervals.icu…; plain HTTP), each once with
   the capabilities it feeds. An isolated project (the demo, test copies) runs only files connectors and those with saved answers
   (config.json → saved_answers: {connector: folder}, passed as --from-dir), never the network. One whose key isn't set, or whose pull fails, is reported; the last data is used.
3. config.json → refresh: the athlete's own extra scripts (e.g. a habit tracker's API), paths relative to the project
   folder; a failure is reported and the refresh goes on.
4. extract.py, metrics.py, build.py (which writes the calendar events, calendar_sync.py).
5. config.json → sources → calendar_out: each calendar connector pushes what changed (docs/calendar.md); a failure is
   reported and the refresh still counts as done.
Works on SPORTS_ROOT (or this engine's project folder).
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from config import CFG, FROM_FILES, ISOLATED, ROOT, SOURCES  # noqa: E402
from connectors import env, refresh_steps, scripts_to_run  # noqa: E402
from sources import load_all  # noqa: E402

HERE = Path(__file__).resolve().parent


def run(label, cmd, must=True):
    print(f"── {label}", flush=True)
    # the steps run from build/: relative folders in the environment are made absolute against where refresh.py was started
    e = {**env(), "SPORTS_ROOT": str(ROOT),
         **{k: str(Path(os.environ[k]).resolve()) for k in ("STRAVA_EXPORT_DIR", "SPORTS_CACHE_DIR") if os.environ.get(k)}}
    r = subprocess.run([sys.executable, *cmd], cwd=HERE, env=e)
    if r.returncode and must:
        sys.exit(f"{label} failed (exit {r.returncode}); stopping")
    if r.returncode:
        print(f"   {label} failed (exit {r.returncode}); going on with the last data")
    return r.returncode == 0


def push_calendars():
    """After the build: the plan's events to each calendar in config.json → sources → calendar_out. Never in an isolated
    project (the demo, test copies): it would write to the athlete's account."""
    names = SOURCES.get("calendar_out", [])
    if not names:
        return
    if ISOLATED:
        print("── calendar: isolated project, nothing pushed")
        return
    connectors, _ = load_all()
    for name in names:
        c = connectors.get(name)
        if c is None or "calendar_out" not in c.provides:
            print(f"── calendar: no calendar connector named {name!r} (python3 connectors.py list)")
        elif why := c.not_ready():
            print(f"── {c.label}: {why}, not pushed")
        else:
            run(c.label, c.command(["calendar_out"]), must=False)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--against", metavar="COMMIT_OR_FOLDER", help="after building, compare the outputs with this reference")
    ap.add_argument("--rebuild", action="store_true", help="pull nothing: validate, measure the runs again and build (a settings change)")
    args = ap.parse_args()
    run("validate", ["validate.py"])
    if args.rebuild:  # config.json changed (the Settings dialog): the streams are as they were, only what's read from them moves
        run("metrics", ["metrics.py"])
        run("build", ["build.py"])
        push_calendars()
        return
    if FROM_FILES:  # no Strava archive: the activity-file folder stands in for it
        run("activity files", ["import_files.py"])
    steps, problems = refresh_steps()
    for p in problems:
        print(f"── connectors: {p}")
    saved = CFG.get("saved_answers", {})
    if ISOLATED:  # the demo or a test copy: only its own files, never the athlete's accounts (config.py → ISOLATED)
        print("── isolated project: no API pulls, no extra scripts" + (f"; saved answers for {', '.join(saved)}" if saved else ""))
        for c, caps in scripts_to_run(steps):  # connectors with saved answers run on them (--from-dir): the demo's test
            if c.name in saved:
                run(f"{c.label} (saved answers)", [*c.command(caps), "--from-dir", str((ROOT / saved[c.name]).resolve())], must=False)
            elif c.kind == "files":  # they only read the project's own folders (the demo's gym export)
                run(c.label, c.command(caps), must=False)
    else:
        for c, caps in scripts_to_run(steps):
            why = c.not_ready()
            if why:
                print(f"── {c.label}: {why}, using the last pull")
            else:
                run(c.label, c.command(caps), must=False)
    for script in [] if ISOLATED else CFG.get("refresh", []):
        run(script, [str(ROOT / script)], must=False)
    run("extract", ["extract.py"])
    run("metrics", ["metrics.py"])
    run("build", ["build.py"])
    push_calendars()
    if args.against:
        run("check", ["check_same.py", "--against", args.against], must=False)


if __name__ == "__main__":
    main()
