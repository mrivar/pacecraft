"""Connector: intervals.icu → runs, shoes, each run's original file, and daily health.

intervals.icu collects activities and HRV, resting HR, sleep and more from Garmin, COROS, Polar, Suunto, Wahoo, Huawei,
Oura, WHOOP and others through their official connections (Apple Watch through HealthFit or BreakAway). Its API is
plain HTTP with a personal key, so refresh.py runs this without an agent. Needs INTERVALS_API_KEY (intervals.icu →
Settings → Developer Settings). Stdlib only, from build/:

    python3 -m sources.intervals                          # everything config.json → sources asks of it
    python3 -m sources.intervals activities fit_files     # only these
    python3 -m sources.intervals --days 365               # a longer first wellness pull (default 180 days)
    python3 -m sources.intervals --from-dir SAMPLE        # saved answers instead of the API (tests, offline):
                                                          # wellness.json, activities.json, gear.json, files/<id>.<ext>[.gz]

Writes, each only for the capabilities asked:
    activities  data/snapshots/runs_intervals_<today>.json: runs since the last pull minus 30 days (renames and shoe
                changes come back), or since the history's last run the first time (120 days with no history)
    gear        data/snapshots/gear_intervals_<today>.json: shoes (gear of type Shoes), when they changed
    fit_files   $SPORTS_CACHE_DIR/fit/<id>.<fit|gpx|tcx>: each new run's original file
    wellness    data/snapshots/wellness_intervals_<today>.json: from the last snapshot's last day minus 3, or --days

The API (OpenAPI spec: https://intervals.icu/api/v1/docs): HTTP basic auth, user name API_KEY; athlete 0 = the key's
own athlete. GET /athlete/0/activities?oldest&newest (id "i…", start_date_local, type Run / TrailRun / VirtualRun, name,
distance m, moving_time, elapsed_time, total_elevation_gain, average_heartrate, max_heartrate, gear {id, name,
distance}, race, sub_type, source); GET /activity/{id}/file (the original file, gzipped; not for activities that came
from Strava: Strava's terms forbid passing them on, so those runs are left out and the athlete is told to connect the
watch to intervals.icu directly); GET /athlete/0/gear (id, type, name, distance m, retired, notes);
GET /athlete/0/wellness (each record's id is its date; hrv RMSSD, hrvSDNN, restingHR, sleepSecs, sleepScore,
avgSleepingHR, steps, stress, atl / ctl). intervals.icu gives no HRV normal range: the build computes it from the
athlete's own nights (pages/common.py → fill_hrv_range). Limits: 10 calls a second, 2500 in 15 minutes.
"""
import argparse
import base64
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True

from sources._common import Http, Refused, Saved, have_file, newest, row, runs_from, save_file, write  # noqa: E402

REQUIRES = 1
LABEL = "intervals.icu"
KIND = "script"
PROVIDES = {"activities", "gear", "fit_files", "wellness"}
ENV = ["INTERVALS_API_KEY"]
COST = "free"
OFFICIAL = True
TESTED = "sample"
SETUP = """Make a free account at intervals.icu and connect your watch there (Settings → Connections: Garmin, COROS, Polar,
Suunto, Wahoo, Huawei…; Apple Watch through the HealthFit or BreakAway app). Connect the watch itself, not Strava:
runs that reach intervals.icu through Strava can't be passed on. Then intervals.icu → Settings → Developer Settings →
API key, set as INTERVALS_API_KEY where your agent runs. New runs, their files, your shoes, HRV, resting heart rate and
sleep then come in at every refresh."""

API = "https://intervals.icu/api/v1"
SOURCE = "intervals.icu"
RUN_TYPES = {"Run", "TrailRun", "VirtualRun"}
FIRST_DAYS = 120  # first runs pull without any history
FIELDS = {  # intervals.icu → the day record (schemas/snapshot.wellness.json)
    "restingHR": "rhr", "sleepScore": "sleep_score", "avgSleepingHR": "sleep_hr", "steps": "steps", "stress": "stress",
    "atl": "load_short", "ctl": "load_long",
}


class Api:
    """The API, or saved answers (--from-dir: wellness.json, activities.json, gear.json, files/<id>.*)."""

    def __init__(self, key: str | None = None, folder: Path | None = None):
        self.saved = Saved(folder) if folder else None
        if key:
            auth = "Basic " + base64.b64encode(f"API_KEY:{key}".encode()).decode()
            self.http = Http(API, {"Authorization": auth})

    def json(self, what: str, **q):
        if self.saved:
            return self.saved.json(what, [])
        return self.http.json({"wellness": "/athlete/0/wellness", "activities": "/athlete/0/activities",
                               "gear": "/athlete/0/gear"}[what], {k: str(v) for k, v in q.items()}) or []

    def file(self, activity_id: str) -> bytes | None:
        if self.saved:
            return self.saved.file(activity_id)
        self.http.pause = 0.15  # at most 10 calls a second
        return self.http.request(f"/activity/{activity_id}/file")


# ── Wellness ─────────────────────────────────────────────────────────────────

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


def pull_wellness(api, today: date, days_back: int):
    last = newest("wellness", SOURCE)
    oldest = date.fromisoformat(last["days"][-1]["date"]) - timedelta(days=3) if last and last["days"] else today - timedelta(days=days_back)
    days = sorted((d for w in api.json("wellness", oldest=oldest, newest=today) if (d := day_record(w))), key=lambda d: d["date"])
    if not days:
        print("intervals.icu: no wellness days with data in that range")
        return
    save("wellness", today, {"notes": f"{len(days)} days, {days[0]['date']} to {days[-1]['date']}", "days": days})
    print(f"intervals.icu: {len(days)} health days ({days[0]['date']} to {days[-1]['date']})")


# ── Runs, shoes, files ───────────────────────────────────────────────────────

def run_row(a: dict) -> dict:
    """An intervals.icu activity → a row of schemas/snapshot.runs.json."""
    num = lambda k, f=round: f(a[k]) if a.get(k) is not None else None
    return row(a["id"], a.get("name"), a["start_date_local"], a.get("distance"), a.get("moving_time") or a.get("elapsed_time"),
               elapsed_time=num("elapsed_time", int), elevation_gain=num("total_elevation_gain", lambda x: round(x, 1)),
               avg_hr=num("average_heartrate"), max_hr=num("max_heartrate"),
               tags=["Race"] if a.get("race") or a.get("sub_type") == "RACE" else [], gear_id=(a.get("gear") or {}).get("id"))


def pull_runs(api, today: date) -> tuple[list[dict], list[dict]]:
    """(run rows, the raw activities) of the window; writes the runs snapshot."""
    oldest = runs_from(SOURCE, today, FIRST_DAYS)
    acts = [a for a in api.json("activities", oldest=oldest, newest=today) if a.get("type") in RUN_TYPES]
    from_strava = [a for a in acts if a.get("source") == "STRAVA"]
    acts = [a for a in acts if a.get("source") != "STRAVA" and a.get("start_date_local")]
    rows = sorted((run_row(a) for a in acts), key=lambda r: r["start_local"])
    if from_strava:
        print(f"intervals.icu: {len(from_strava)} runs came from Strava, which intervals.icu may not pass on: left out. "
              "Connect your watch to intervals.icu directly (Settings → Connections) to get them.")
    if rows:
        save("runs", today, {"notes": f"{len(rows)} runs since {oldest}", "runs": rows})
    print(f"intervals.icu: {len(rows)} runs since {oldest}")
    return rows, acts


def shoe(g: dict) -> dict:
    out = {"id": str(g["id"]), "name": g.get("name") or "Shoes", "retired": bool(g.get("retired")),
           "total_m": round(g.get("distance") or 0)}
    if g.get("notes"):
        out["description"] = g["notes"]
    for src, dst in (("purchased", "bought"), ("retired", "retired_on")):  # dates, when intervals.icu has them
        if isinstance(g.get(src), str) and g[src][:4].isdigit():
            out[dst] = g[src][:10]
    return out


def pull_gear(api, today: date, acts: list[dict]):
    shoes = {s["id"]: s for g in api.json("gear") if g.get("type") == "Shoes" for s in [shoe(g)]}
    for a in acts:  # a shoe on a run that the gear list doesn't hold (shouldn't happen): keep what the run says
        g = a.get("gear") or {}
        if g.get("id") and str(g["id"]) not in shoes:
            shoes[str(g["id"])] = shoe(g)
    shoes = sorted(shoes.values(), key=lambda s: s["id"])
    last = newest("gear", SOURCE)
    if last and last["shoes"] == shoes:
        print("intervals.icu: shoes unchanged")
        return
    save("gear", today, {"notes": f"{len(shoes)} shoes", "shoes": shoes})
    print(f"intervals.icu: {len(shoes)} shoes")


def pull_files(api, rows: list[dict]):
    got = missing = 0
    for r in rows:
        if have_file(r["id"]):
            continue
        if save_file(r["id"], api.file(r["id"])):
            got += 1
        else:
            missing += 1
    print(f"intervals.icu: {got} run files downloaded" + (f", {missing} without a file (summary only)" if missing else ""))


def save(kind: str, today: date, body: dict):
    write(kind, "intervals", SOURCE, today, body)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capabilities", nargs="*", help=f"what to pull: {', '.join(sorted(PROVIDES))} (default: all)")
    ap.add_argument("--days", type=int, default=180, help="first wellness pull: how many days back (default 180)")
    ap.add_argument("--from-dir", type=Path, help="read saved answers from this folder instead of calling the API")
    ap.add_argument("--from-file", type=Path, help="older form: a saved wellness answer (implies only wellness)")
    args = ap.parse_args()
    caps = set(args.capabilities) or set(PROVIDES)
    if caps - PROVIDES:
        ap.error(f"intervals.icu doesn't provide {', '.join(sorted(caps - PROVIDES))}")
    today = date.today()
    if args.from_file:  # a single saved wellness answer
        api, caps = Api(folder=args.from_file.parent), {"wellness"}
        api.saved.json = lambda what, default=None: json.loads(args.from_file.read_text()) if what == "wellness" else default
    elif args.from_dir:
        api = Api(folder=args.from_dir)
    else:
        key = os.environ.get("INTERVALS_API_KEY")
        if not key:
            sys.exit("INTERVALS_API_KEY must be set (SETUP.md → Environment)")
        api = Api(key=key)
    try:
        pull(api, caps, today, args.days)
    except Refused as e:
        sys.exit(f"intervals.icu refused the key ({e}): check INTERVALS_API_KEY (Settings → Developer Settings)")


def pull(api, caps: set, today: date, days_back: int):
    if caps & {"activities", "gear", "fit_files"}:
        if "activities" in caps:
            rows, acts = pull_runs(api, today)
        else:  # files or shoes for the runs already pulled
            last = newest("runs", SOURCE)
            rows, acts = (last["runs"] if last else []), []
        if "gear" in caps:
            pull_gear(api, today, acts)
        if "fit_files" in caps:
            pull_files(api, rows)
    if "wellness" in caps:
        pull_wellness(api, today, days_back)


if __name__ == "__main__":
    main()
