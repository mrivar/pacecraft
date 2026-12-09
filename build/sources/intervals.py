"""Connector: intervals.icu wellness → data/snapshots/wellness_<today>.json (the daily health the Recovery page reads).

intervals.icu collects HRV, resting HR, sleep and more from Garmin, Polar, Suunto, COROS, Oura, WHOOP and others
(docs/integrations.md). Its API is plain HTTP with a personal key, so refresh.py runs this without an agent when
config.json → sources.wellness is "intervals". Needs INTERVALS_API_KEY (intervals.icu → Settings → Developer
Settings). Stdlib only, from build/:

    python3 -m sources.intervals                       # from the last snapshot (or 180 days back) to today
    python3 -m sources.intervals --days 365            # a longer first pull
    python3 -m sources.intervals --from-file wellness.json   # convert a saved API answer (tests, offline)

The API: GET /api/v1/athlete/0/wellness?oldest=YYYY-MM-DD&newest=YYYY-MM-DD, HTTP basic auth with the user name
API_KEY; athlete 0 = the key's own athlete. Each record's `id` is its date. Fields used (others are ignored):
hrv (RMSSD, ms), hrvSDNN (when there is no RMSSD), restingHR, sleepSecs, sleepScore, avgSleepingHR, steps, stress,
atl / ctl (intervals.icu's acute and chronic training load). intervals.icu gives no HRV normal range: the build
computes it from the athlete's own nights (pages/common.py → fill_hrv_range).
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True

import snapshots  # noqa: E402

REQUIRES = 1
LABEL = "intervals.icu"
KIND = "script"
PROVIDES = {"wellness"}
ENV = ["INTERVALS_API_KEY"]
COST = "free"
OFFICIAL = True
TESTED = "sample"
SETUP = """Make a free account at intervals.icu and connect your watch there (Settings → Connections: Garmin, COROS, Polar,
Suunto, Wahoo…; Apple Watch through the HealthFit app). Then intervals.icu → Settings → Developer Settings → API key,
set as INTERVALS_API_KEY where your agent runs. HRV, resting heart rate and sleep then come in at every refresh."""

API = "https://intervals.icu/api/v1"
FIELDS = {  # intervals.icu → the day record (schemas/snapshot.wellness.json)
    "restingHR": "rhr", "sleepScore": "sleep_score", "avgSleepingHR": "sleep_hr", "steps": "steps", "stress": "stress",
    "atl": "load_short", "ctl": "load_long",
}


def get(path: str, key: str):
    auth = base64.b64encode(f"API_KEY:{key}".encode()).decode()
    req = urllib.request.Request(API + path, headers={"Authorization": f"Basic {auth}", "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f"intervals.icu refused the key ({e.code}): check INTERVALS_API_KEY (Settings → Developer Settings)")
            if attempt == 2:
                raise
        except OSError as e:
            if attempt == 2:
                raise
            print(f"retrying {path}: {e}", file=sys.stderr)
        time.sleep(2 * (attempt + 1))


def day_record(w: dict) -> dict | None:
    """One intervals.icu wellness record → a day record, or None when it holds nothing the pages use."""
    d = {"date": w["id"]}
    if w.get("hrv"):
        d["hrv"] = round(w["hrv"])
    elif w.get("hrvSDNN"):
        d["hrv"], d["hrv_kind"] = round(w["hrvSDNN"]), "sdnn"
    if w.get("sleepSecs"):
        d["sleep_min"] = round(w["sleepSecs"] / 60)
    for src, dst in FIELDS.items():
        if w.get(src) is not None and w[src] != 0:  # missing values are omitted, never 0
            d[dst] = round(w[src]) if isinstance(w[src], float) else w[src]
    return d if len(d) > 1 else None


def last_pulled() -> date | None:
    for s in reversed(snapshots.files("wellness")):
        doc = json.loads(s.read_text())
        if doc.get("source") == "intervals.icu" and doc["days"]:
            return date.fromisoformat(doc["days"][-1]["date"])
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capabilities", nargs="*", help="what to pull (default: all it provides: wellness)")
    ap.add_argument("--days", type=int, default=180, help="first pull: how many days back (default 180)")
    ap.add_argument("--from-file", type=Path, help="convert a saved API answer instead of calling the API")
    args = ap.parse_args()
    today = date.today()
    if args.from_file:
        raw = json.loads(args.from_file.read_text())
    else:
        key = os.environ.get("INTERVALS_API_KEY")
        if not key:
            sys.exit("INTERVALS_API_KEY must be set (SETUP.md → Environment)")
        last = last_pulled()
        oldest = last - timedelta(days=3) if last else today - timedelta(days=args.days)  # overlap: late syncs
        raw = get(f"/athlete/0/wellness?oldest={oldest}&newest={today}", key)
    days = sorted((d for w in raw if (d := day_record(w))), key=lambda d: d["date"])
    if not days:
        print("intervals.icu: no wellness days with data in that range")
        return
    out = snapshots.path_for("wellness", today.isoformat())
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {"source": "intervals.icu", "fetched": today.isoformat(),
           "notes": f"{len(days)} days, {days[0]['date']} to {days[-1]['date']}", "days": days}
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"intervals.icu: {len(days)} days ({days[0]['date']} to {days[-1]['date']}) → {out.name}")


if __name__ == "__main__":
    main()
