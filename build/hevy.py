"""Hevy workouts → $SPORTS_CACHE_DIR/hevy/workouts.json (full history, re-pulled each time).

Hevy is the source of truth for strength work (the COROS copies on Strava have generic exercise names and
often wrong weights). Unlike the MCPs, the Hevy API is plain HTTP, so this script calls it itself.
Needs HEVY_API_KEY (Hevy Pro → Settings → Developer), set in the environment (SETUP.md → Environment). Stdlib only:
    python3 hevy.py

Also stores each exercise's template (primary / secondary muscle groups, equipment), which metrics.py uses to
tell leg sessions from upper-body ones. Templates already in the cache aren't fetched again.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

API = "https://api.hevyapp.com/v1"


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


def main():
    key = os.environ.get("HEVY_API_KEY")
    if not key:
        sys.exit("HEVY_API_KEY must be set (SETUP.md → Environment)")
    from config import CACHE_DIR  # SPORTS_CACHE_DIR, else .cache/ in the project folder
    out = CACHE_DIR / "hevy" / "workouts.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(out.read_text()) if out.exists() else {}

    workouts, page = [], 1
    while True:
        d = get(f"/workouts?page={page}&pageSize=10", key)
        workouts += d["workouts"]
        if page >= d["page_count"]:
            break
        page += 1

    templates = old.get("templates", {})
    for tid in sorted({e["exercise_template_id"] for w in workouts for e in w["exercises"]} - templates.keys()):
        t = get(f"/exercise_templates/{tid}", key)
        templates[tid] = {k: t.get(k) for k in ("title", "type", "primary_muscle_group", "secondary_muscle_groups", "equipment")}

    out.write_text(json.dumps({"fetched": datetime.now().isoformat(timespec="minutes"), "workouts": workouts, "templates": templates},
                              ensure_ascii=False))
    days = sorted(w["start_time"][:10] for w in workouts)
    print(f"{len(workouts)} workouts ({days[0]} → {days[-1]}), {len(templates)} exercise templates → {out}")


if __name__ == "__main__":
    main()
