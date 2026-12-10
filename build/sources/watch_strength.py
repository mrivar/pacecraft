"""Connector: the watch's own strength recordings → gym sessions set by set (data/snapshots/strength_watch_strength_<date>.json).

For athletes who log no gym app: a watch's strength mode records each set (reps, the weight if typed, its time) and
which exercise group it was, in the activity's FIT file (`set` messages, FIT profile: exercise_category). The files are
`$SPORTS_CACHE_DIR/fit_strength/*.fit`: the COROS MCP connector saves them there (coros_mcp.md → other_sports); any
other watch's strength FIT files can be copied there too. Titles come from the watch's records (`coros_other`
snapshots) when they name the session, else "Strength".

What a watch knows is coarser than a gym app:
- the exercise is a group, not a movement: COROS sets "squat" for any leg exercise, "pull up" for rows too, "shoulder
  press" for a whole shoulder day. Each run of sets in the same group becomes one exercise named after the group
  ("Squat", "Bench Press", "Pull Up"), and muscles follow that name (exercises.py);
- weights only when typed on the watch; reps as counted (often off by one or two); no warm-ups, no RPE.
So with a gym app, leave this out: the app's sessions are better, and the watch's heart rate and set timing are
already added to them (metrics.py → watch_detail). Named after a gym app in config.json → sources.strength, its
sessions only fill days the app has none (strength_log.py: the same session from two connectors).

Checked on real COROS files: the groups match the gym app's exercises they were paired with (bench press → presses,
squat → legs, core → core). Stdlib only:
    cd build && python3 -m sources.watch_strength
"""
import json
import sys
from datetime import datetime, timezone

sys.dont_write_bytecode = True

import fit_lite  # noqa: E402
import snapshots  # noqa: E402
from config import CACHE_DIR  # noqa: E402

REQUIRES = 1
LABEL = "Watch strength recordings"
KIND = "files"
PROVIDES = {"strength"}
COST = "free"
OFFICIAL = True
TESTED = "live"
SETUP = """No gym app? Record your gym sessions with the watch's strength mode, pressing the lap button after each set. With
a COROS watch the COROS connector saves the files by itself; with another watch, copy each strength activity's FIT file
into the fit_strength folder of the cache. The Strength page then shows them, with exercise groups (squat, bench
press, pull-up…) rather than exact exercises."""

# FIT profile → exercise_category, as names the engine's rules read (exercises.py)
CATEGORY = {0: "Bench Press", 1: "Calf Raise", 2: "Cardio", 3: "Carry", 4: "Chop", 5: "Core", 6: "Crunch", 7: "Curl",
            8: "Deadlift", 9: "Chest Fly", 10: "Hip Raise", 11: "Hip Stability", 12: "Hip Swing", 13: "Hyperextension",
            14: "Lateral Raise", 15: "Leg Curl", 16: "Leg Raise", 17: "Lunge", 18: "Olympic Lift", 19: "Plank",
            20: "Plyo Jump", 21: "Pull Up", 22: "Push Up", 23: "Row", 24: "Shoulder Press", 25: "Shoulder Stability",
            26: "Shrug", 27: "Sit Up", 28: "Squat", 29: "Total Body", 30: "Triceps Extension", 31: "Warm Up", 32: "Run"}
LABEL_ON_PAGES = "watch"


def titles() -> dict[str, str]:
    """{record id: the watch's name for it} from the coros_other snapshots."""
    out = {}
    for p in snapshots.files("coros_other"):
        for r in json.loads(p.read_text()).get("activities", []):
            if r.get("label_id") and r.get("name"):
                out[str(r["label_id"])] = r["name"]
    return out


def session(path, title: str | None) -> dict | None:
    sets = fit_lite.read_sets(path.read_bytes())
    act = [x for x in sets if x["active"] and (x["reps"] or x["duration"])]
    if not act:
        return None
    exercises = []
    for x in act:
        name = CATEGORY.get(x["category"], "Set")
        kind = "warmup" if x["category"] == 31 else "working"  # 31: the watch's own warm-up group
        if not exercises or exercises[-1]["name"] != name:
            exercises.append({"name": name, "sets": []})
        st = {"kind": kind, "kg": x["kg"] or None, "reps": x["reps"] or None,
              "seconds": None if x["reps"] else round(x["duration"])}
        exercises[-1]["sets"].append({k: v for k, v in st.items() if v is not None})
    iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds")
    return {"id": f"watch-{path.stem}", "start": iso(sets[0]["start"]), "end": iso(max(x["end"] for x in sets)),
            "title": title or "Strength", "exercises": exercises}


def main():
    import strength_log
    folder = CACHE_DIR / "fit_strength"
    files = sorted(folder.glob("*.fit")) if folder.is_dir() else []
    if not files:
        print(f"watch_strength: no strength FIT files in {folder}")
        return
    names = titles()
    out = [s for p in files if (s := session(p, names.get(p.stem)))]
    path = strength_log.write_changes("watch_strength", LABEL_ON_PAGES, out)
    print(f"watch_strength: {len(out)} sessions from {len(files)} files → {path.name if path else 'no changes'}")


if __name__ == "__main__":
    main()
