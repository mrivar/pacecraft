"""Connector: Hevy's API → gym sessions set by set (data/snapshots/strength_hevy_<date>.json).

Hevy is the source of truth for strength work (the COROS copies on Strava have generic exercise names and
often wrong weights). Unlike the MCPs, the Hevy API is plain HTTP, so refresh.py runs this itself.
Needs HEVY_API_KEY (Hevy Pro → Settings → Developer), set in the environment (SETUP.md → Environment). Stdlib only:
    cd build && python3 -m sources.hevy

Each pull lists every workout and writes only what changed since the previous snapshots, plus a `deleted` entry for a
workout no longer in Hevy (strength_log.write_changes; schemas/snapshot.strength.json). Each exercise carries its
template's muscles, equipment and type, which Hevy knows better than the name rules (exercises.py). Templates are
cached in $SPORTS_CACHE_DIR/hevy/templates.json and not fetched again. Without Hevy Pro: the hevy_csv connector reads
the app's CSV export instead.
"""
import json
import os
import sys
import time
import urllib.request

REQUIRES = 1
LABEL = "Hevy"
KIND = "script"
PROVIDES = {"strength"}
ENV = ["HEVY_API_KEY"]
COST = "Hevy Pro (the API key comes with it)"
OFFICIAL = True
TESTED = "live"
SETUP = """Log your gym sessions in the Hevy app. With Hevy Pro: Hevy → Settings → Developer → copy the API key, and set it
as HEVY_API_KEY where your agent runs. Every session then shows on the Strength page, set by set. No Pro? Use the
hevy_csv connector (the app's CSV export) instead."""

API = "https://api.hevyapp.com/v1"
KIND_OF_SET = {"normal": "working", "warmup": "warmup", "dropset": "drop", "failure": "failure"}
TEMPLATE_KEYS = ("title", "type", "primary_muscle_group", "secondary_muscle_groups", "equipment")


def get(path: str, key: str):
    req = urllib.request.Request(API + path, headers={"api-key": key, "accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except OSError as e:
            if attempt == 2:
                raise
            print(f"retrying {path}: {e}", file=sys.stderr)
            time.sleep(2 * (attempt + 1))


def convert(doc: dict) -> list[dict]:
    """Hevy's workouts and their templates ({"workouts": [...], "templates": {id: {...}}}) → snapshot sessions.
    Also reads the older cache ($SPORTS_CACHE_DIR/hevy/workouts.json), which had this shape (strength_log.py)."""
    tpl = doc.get("templates", {})
    out = []
    for w in doc["workouts"]:
        exs = []
        for e in w["exercises"]:
            t = tpl.get(e["exercise_template_id"], {})
            x = {"name": e["title"], "app_id": e["exercise_template_id"], "muscle": t.get("primary_muscle_group"),
                 "secondary": t.get("secondary_muscle_groups") or [], "equipment": t.get("equipment"), "type": t.get("type"),
                 "notes": e.get("notes"), "superset": e.get("superset_id"),
                 "sets": [{k: v for k, v in (("kind", KIND_OF_SET.get(s["type"], "working")), ("kg", s.get("weight_kg")),
                                             ("reps", s.get("reps")), ("seconds", s.get("duration_seconds")),
                                             ("meters", s.get("distance_meters")), ("rpe", s.get("rpe"))) if v is not None}
                          for s in e["sets"]]}
            exs.append({k: v for k, v in x.items() if v is not None and not (k in ("muscle", "equipment", "type") and not v)})
        s = {"id": w["id"], "start": w["start_time"], "end": w.get("end_time"), "title": w["title"],
             "notes": w.get("description") or None, "routine_id": w.get("routine_id"), "exercises": exs}
        out.append({k: v for k, v in s.items() if v is not None})
    return out


def main():
    key = os.environ.get("HEVY_API_KEY")
    if not key:
        sys.exit("HEVY_API_KEY must be set (SETUP.md → Environment)")
    import strength_log
    from config import CACHE_DIR  # SPORTS_CACHE_DIR, else .cache/ in the project folder
    cache = CACHE_DIR / "hevy" / "templates.json"
    cache.parent.mkdir(parents=True, exist_ok=True)
    old = CACHE_DIR / "hevy" / "workouts.json"  # the older cache: its templates save the calls
    templates = (json.loads(cache.read_text()) if cache.exists()
                 else json.loads(old.read_text()).get("templates", {}) if old.exists() else {})

    workouts, page = [], 1
    while True:
        d = get(f"/workouts?page={page}&pageSize=10", key)
        workouts += d["workouts"]
        if page >= d["page_count"]:
            break
        page += 1

    for tid in sorted({e["exercise_template_id"] for w in workouts for e in w["exercises"]} - templates.keys()):
        t = get(f"/exercise_templates/{tid}", key)
        templates[tid] = {k: t.get(k) for k in TEMPLATE_KEYS}
    cache.write_text(json.dumps(templates, ensure_ascii=False))

    sessions = convert({"workouts": workouts, "templates": templates})
    out = strength_log.write_changes("hevy", LABEL, sessions)
    days = sorted(s["start"][:10] for s in sessions)
    span = f" ({days[0]} → {days[-1]})" if days else ""
    print(f"{len(sessions)} workouts{span}, {len(templates)} exercise templates → {out or 'no changes'}")


if __name__ == "__main__":
    main()
