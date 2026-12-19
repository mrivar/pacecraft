"""Check the strength connectors end to end, in a throwaway project: every gym-app format, written from the same
sessions (strength_samples.py), read back by its connector, merged by strength_log.py.

    python3 check_strength.py            # exit code 1 if anything fails; touches no project of yours

What it checks:
- each CSV connector finds its own app's file among the others (by its header) and reads the sessions back: start,
  exercises and sets, less what its format can't hold (Fitbod: names, ends, RPE, drop sets; JEFIT: warm-ups, RPE, time
  sets; Strava: warm-ups, drop sets, RPE; LOSSES below); Strava's MCP through the pull the agent saves;
- the snapshots pass their schema; a second pull of the same export writes nothing;
- Strava's pull (copied by the agent): a broken entry is skipped and reported, sets that differ between two pulls are
  reported, and a second copy of one session (the watch and an app both send it) replaces the first when it has more sets;
- the same sessions from five sources are one each (the first connector in `sources.strength` owns them, the others' ids
  in `alt_ids`); a session deleted from one export comes back as `deleted` and another app's copy takes over.

Run it after changing a strength connector, _strength_csv.py, strength_log.py or exercises.py. It checks the readers
against the layouts they're written for, not against the apps: a real export does that (docs/connectors.md → Strength).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TZ = "Europe/Madrid"

SESSIONS = [
    {"start": "2026-11-02T18:00:00", "end": "2026-11-02T19:05:00", "title": "Legs A", "exercises": [
        {"name": "Squat (Barbell)", "sets": [{"kind": "warmup", "kg": 40, "reps": 10}, {"kind": "working", "kg": 80, "reps": 6, "rpe": 8},
                                             {"kind": "working", "kg": 80, "reps": 6, "rpe": 8.5}]},
        {"name": "Romanian Deadlift (Barbell)", "sets": [{"kind": "working", "kg": 70, "reps": 8}, {"kind": "drop", "kg": 50, "reps": 10}]},
        {"name": "Plank", "sets": [{"kind": "working", "seconds": 60}]}]},
    {"start": "2026-11-05T07:30:00", "end": "2026-11-05T08:20:00", "title": "Push", "exercises": [
        {"name": "Bench Press (Dumbbell)", "sets": [{"kind": "working", "kg": 24.5, "reps": 10}, {"kind": "working", "kg": 24.5, "reps": 9}]},
        {"name": "Pull Up (Weighted)", "sets": [{"kind": "working", "kg": 5, "reps": 6}]},
        {"name": "Rowing Machine", "sets": [{"kind": "working", "seconds": 300, "meters": 1200}]}]},
    {"start": "2026-11-08T23:15:00", "end": "2026-11-09T00:00:00", "title": "Late pull", "exercises": [
        {"name": "Lat Pulldown (Cable)", "sets": [{"kind": "working", "kg": 55, "reps": 10, "rpe": 9}]}]},
]
CONNECTORS = ("hevy_csv", "strong_csv", "fitbod_csv", "jefit_csv", "strava_mcp")  # sources.strength, in this order
# strava_mcp has no export: its sample is the pull the agent saves, read by its converter
MODULE = {"strava_mcp": "_strava_strength"}


def expected(fmt: str, s: dict) -> dict:
    """What a format can carry of a session (LOSSES): the sessions as its connector should read them back."""
    exs = []
    for e in s["exercises"]:
        sets = []
        for st in e["sets"]:
            st = dict(st)
            if fmt == "fitbod_csv":  # warm-up or not, no RPE
                st.pop("rpe", None)
                st["kind"] = "warmup" if st["kind"] == "warmup" else "working"
            if fmt == "strava_mcp":  # every set working, no RPE
                st.pop("rpe", None)
                st["kind"] = "working"
            if fmt == "jefit_csv":  # weight x reps only, no warm-ups
                if st["kind"] == "warmup" or not st.get("reps"):
                    continue
                st = {"kind": "working", "kg": st.get("kg"), "reps": st["reps"]}
            sets.append({k: v for k, v in st.items() if v is not None})
        if sets:
            exs.append({"name": e["name"], "sets": sets})
    return {"title": "Workout" if fmt in ("fitbod_csv", "jefit_csv") else s["title"], "exercises": exs}


def instant(s: str) -> datetime:
    t = datetime.fromisoformat(s)
    return t if t.tzinfo else t.replace(tzinfo=ZoneInfo(TZ))


def strava_checks(tmp: Path, env: dict, pull, fails: list[str]):
    """Strava's MCP: the pull file is copied by the agent, and one session can reach Strava twice (watch and app)."""
    folder = tmp / ".cache" / "strava_strength"
    first = json.loads((folder / "2026-11-10.json").read_text())["activities"]
    # a second copy of the Push session (the watch's: started 2 min later, one set more): it replaces the first copy
    copy = {**first[1], "id": "9100", "start_local": first[1]["start_local"][:14] + "32:00",
            "exercise_sets": first[1]["exercise_sets"] + first[1]["exercise_sets"][:1]}
    edited = {**first[2], "exercise_sets": first[2]["exercise_sets"] * 2}  # differs from the earlier pull
    broken = {"id": "abc", "start_local": "yesterday", "exercise_sets": "none"}
    (folder / "2026-11-11.json").write_text(json.dumps({"fetched": "2026-11-11", "activities": [copy, edited, broken]}))
    out = pull("strava_mcp")
    if "9100" not in out or "copy of" not in out:
        fails.append(f"strava_mcp: a second copy of a session wasn't folded: {out}")
    if "activity abc" not in out or "skipped" not in out:
        fails.append(f"strava_mcp: a broken entry wasn't reported: {out}")
    if f"activity {first[2]['id']}" not in out or "differ" not in out:
        fails.append(f"strava_mcp: sets differing between two pulls weren't reported: {out}")
    snap = json.loads(next((tmp / "data" / "snapshots").glob("strength_strava_mcp_*.json")).read_text())["sessions"]
    ids = {x["id"] for x in snap if not x.get("deleted")}
    if "9100" not in ids or first[1]["id"] in ids:
        fails.append(f"strava_mcp: expected the fuller copy 9100 to replace {first[1]['id']}: {sorted(ids)}")


def main():
    sys.path.insert(0, str(HERE))
    import strength_samples
    fails = []
    tmp = Path(tempfile.mkdtemp(prefix="pacecraft-strength-"))
    try:
        cfg = json.loads((HERE.parent / "demo" / "config.json").read_text())
        for k in ("saved_answers", "plugins", "athlete_file"):
            cfg.pop(k, None)
        cfg.update({"isolated": True, "timezone": TZ, "units": "metric", "sources": {"strength": list(CONNECTORS)}})
        (tmp / "config.json").write_text(json.dumps(cfg))
        (tmp / "strength-files").mkdir()
        (tmp / ".cache" / "strava_strength").mkdir(parents=True)

        def sample(c, sessions):
            path = tmp / ".cache" / "strava_strength" / "2026-11-10.json" if c == "strava_mcp" else tmp / "strength-files" / f"{c}.csv"
            path.write_text(strength_samples.write(c, sessions, TZ))

        for c in CONNECTORS:
            sample(c, SESSIONS)
        env = {**os.environ, "SPORTS_ROOT": str(tmp)}

        def pull(c):
            r = subprocess.run([sys.executable, "-m", f"sources.{MODULE.get(c, c)}", "strength"], cwd=HERE, env=env, capture_output=True, text=True)
            if r.returncode:
                fails.append(f"{c}: exit {r.returncode}: {r.stderr.strip()[-300:]}")
            return r.stdout.strip()

        for c in CONNECTORS:
            print(f"  {pull(c)}")
        snaps = sorted((tmp / "data" / "snapshots").glob("strength_*.json"))
        r = subprocess.run([sys.executable, "validate.py", *map(str, snaps)], cwd=HERE, env=env, capture_output=True, text=True)
        if r.returncode:
            fails.append(f"schema: {r.stdout.strip()}")
        for c in CONNECTORS:
            p = next((x for x in snaps if x.name.startswith(f"strength_{c}_")), None)
            if not p:
                fails.append(f"{c}: no snapshot")
                continue
            got = sorted(json.loads(p.read_text())["sessions"], key=lambda s: instant(s["start"]))
            if len(got) != len(SESSIONS):
                fails.append(f"{c}: {len(got)} sessions, expected {len(SESSIONS)}")
                continue
            for want, have in zip(SESSIONS, got):
                if abs((instant(have["start"]) - instant(want["start"])).total_seconds()) >= 60:
                    fails.append(f"{c}: start {have['start']} ≠ {want['start']}")
                exp = expected(c, want)
                if {"title": have["title"], "exercises": [{"name": e["name"], "sets": e["sets"]} for e in have["exercises"]]} != exp:
                    fails.append(f"{c}: {want['title']} read as {json.dumps(have['exercises'])[:300]}, expected {json.dumps(exp['exercises'])[:300]}")

        before = {p: p.read_text() for p in snaps}
        for c in CONNECTORS:  # the same exports again: nothing new
            out = pull(c)
            if "no changes" not in out:
                fails.append(f"{c}: a second pull of the same export wrote something: {out}")
        if any(p.read_text() != t for p, t in before.items()):
            fails.append("a second pull changed a snapshot")

        def log():
            r = subprocess.run([sys.executable, "-c", "import json, strength_log; print(json.dumps([[s['connector'], s['start'], "
                                "sorted(s['alt_ids'])] for s in strength_log.sessions()]))"], cwd=HERE, env=env, capture_output=True, text=True)
            if r.returncode:
                fails.append(f"strength_log: {r.stderr.strip()[-300:]}")
                return []
            return json.loads(r.stdout)

        merged = log()
        if [m[0] for m in merged] != ["hevy_csv"] * len(SESSIONS) or any(len(m[2]) != len(CONNECTORS) - 1 for m in merged):
            fails.append(f"merging five sources: {merged}")
        # the first session deleted in Hevy: a `deleted` entry, and Strong's copy (next in sources.strength) takes over
        sample("hevy_csv", SESSIONS[1:])
        pull("hevy_csv")
        hevy = json.loads(next((tmp / "data" / "snapshots").glob("strength_hevy_csv_*.json")).read_text())["sessions"]
        if sum(1 for s in hevy if s.get("deleted")) != 1:
            fails.append("deleting a session from the export left no `deleted` entry")
        merged = log()
        if len(merged) != len(SESSIONS) or merged[0][0] != "strong_csv":
            fails.append(f"after deleting from Hevy, expected Strong to own the first session: {merged}")
        strava_checks(tmp, env, pull, fails)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in fails:
        print(f"✗ {f}")
    print(f"strength connectors: {len(CONNECTORS)} formats, {len(SESSIONS)} sessions: {'ok' if not fails else f'{len(fails)} problems'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
