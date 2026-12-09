"""Example script: daily scores logged in Habitify → data/scores.json (for examples/plugins/daily_score.py).

An example to copy, not part of the engine: copy it into your project's scripts/, fill in SCORES, and add it to
config.json → refresh ("scripts/habitify_scores.py") so build/refresh.py runs it before the build. It shows the pattern
for any app with an API: fetch, turn into the documented file format, write; the build only ever reads the file.

Habitify: log the score as the habit's value each day (e.g. a habit "Morning pain" with a value of 0–10). The REST API
needs HABITIFY_API_KEY (Habitify → Settings → API, a paid plan). Each habit's id comes from the API's list of your
habits (see Habitify's API documentation). Calls go through curl: Habitify's firewall has answered Python's urllib
with 403 (error 1010). Stdlib only:

    python3 habitify_scores.py
"""

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

API = "https://api.habitify.me/v2"
OUT = Path(os.environ.get("SPORTS_ROOT") or Path(__file__).resolve().parent.parent) / "data" / "scores.json"

# key in data/scores.json → the habit and how to show it (the fields of schemas/scores.json, without "days")
SCORES = {
    "knee": {"habit_id": "YOUR-HABIT-ID", "since": "2026-01-01",
             "label": "Right knee", "what": "Morning pain, 0–10", "scale": 10, "limit": 3,
             "rule": "3/10 or more after a session → next day easy, no jumps",
             "missing": 0},  # a day not logged counts as 0 (no pain); None leaves a gap
}


def get(path, key, **params):
    r = subprocess.run(["curl", "-sS", "--fail-with-body", "--retry", "2", "-H", f"X-API-Key: {key}",
                        "-H", "Accept: application/json", f"{API}{path}?{urlencode(params)}"], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{path}: {r.stderr.strip()} {r.stdout[:200]}")
    return json.loads(r.stdout)


def all_logs(habit_id, since, today, key):
    """Every log of one habit between two dates (the API pages by 100)."""
    logs, offset = [], 0
    while True:
        d = get(f"/habits/{habit_id}/logs", key, startDate=since, endDate=today, limit=100, offset=offset)
        logs += d["data"]
        offset += 100
        if offset >= d["pagination"]["total"]:
            return logs


def main():
    key = os.environ.get("HABITIFY_API_KEY")
    if not key:
        sys.exit("HABITIFY_API_KEY must be set")
    today = date.today().isoformat()
    doc = json.loads(OUT.read_text()) if OUT.exists() else {}  # keeps scores written by the agent or other scripts
    for name, s in SCORES.items():
        day = {}
        for x in all_logs(s["habit_id"], s["since"], today, key):  # several logs on one day add up, as in the app
            day[x["date"]] = day.get(x["date"], 0) + x["value"]
        doc[name] = {**{k: v for k, v in s.items() if k not in ("habit_id", "since")}, "source": "habitify",
                     "days": [{"date": d, "score": v} for d, v in sorted(day.items())]}
        print(f"{s['label']}: {len(day)} logged days, highest {max(day.values(), default=0):g}")
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()
