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
import csv
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True

import snapshots  # noqa: E402
from config import CACHE_DIR, EXPORT_DIR, LOCAL_TZ  # noqa: E402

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


class Live:
    """The API. Cloudflare in front of it may refuse Python's default user agent, so this one names itself."""

    def __init__(self, key: str):
        self.auth = "Basic " + base64.b64encode(f"API_KEY:{key}".encode()).decode()

    def _get(self, path: str) -> bytes:
        req = urllib.request.Request(API + path, headers={"Authorization": self.auth, "Accept": "*/*",
                                                          "User-Agent": "Mozilla/5.0 (compatible; pacecraft)"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    sys.exit(f"intervals.icu refused the key ({e.code}): check INTERVALS_API_KEY (Settings → Developer Settings)")
                if e.code == 429:
                    time.sleep(int(e.headers.get("Retry-After") or 30))
                    continue
                if attempt == 3 or e.code == 404:
                    raise
            except OSError as e:
                if attempt == 3:
                    raise
                print(f"retrying {path}: {e}", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
        raise OSError(f"{path}: still limited after retries")

    def json(self, what: str, **q):
        paths = {"wellness": "/athlete/0/wellness", "activities": "/athlete/0/activities", "gear": "/athlete/0/gear"}
        query = "&".join(f"{k}={v}" for k, v in q.items())
        return json.loads(self._get(paths[what] + (f"?{query}" if query else "")))

    def file(self, activity_id: str) -> bytes | None:
        time.sleep(0.15)  # at most 10 calls a second
        try:
            return self._get(f"/activity/{activity_id}/file")
        except urllib.error.HTTPError as e:
            if e.code in (404, 422):
                return None
            raise


class Saved:
    """Saved answers in a folder, for tests and offline runs (the query is ignored)."""

    def __init__(self, folder: Path):
        self.folder = folder

    def json(self, what: str, **q):
        p = self.folder / f"{what}.json"
        return json.loads(p.read_text()) if p.exists() else []

    def file(self, activity_id: str) -> bytes | None:
        p = next(iter(sorted((self.folder / "files").glob(f"{activity_id}.*"))), None)
        return p.read_bytes() if p else None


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


def newest(kind: str):
    """This connector's newest snapshot of a kind, as a document, or None."""
    for s in reversed(snapshots.files(kind)):
        doc = json.loads(s.read_text())
        if doc.get("source") == SOURCE:
            return doc
    return None


def pull_wellness(api, today: date, days_back: int):
    last = newest("wellness")
    oldest = date.fromisoformat(last["days"][-1]["date"]) - timedelta(days=3) if last and last["days"] else today - timedelta(days=days_back)
    days = sorted((d for w in api.json("wellness", oldest=oldest, newest=today) if (d := day_record(w))), key=lambda d: d["date"])
    if not days:
        print("intervals.icu: no wellness days with data in that range")
        return
    write("wellness", today, {"notes": f"{len(days)} days, {days[0]['date']} to {days[-1]['date']}", "days": days})
    print(f"intervals.icu: {len(days)} health days ({days[0]['date']} to {days[-1]['date']})")


# ── Runs, shoes, files ───────────────────────────────────────────────────────

def history_end() -> date | None:
    """The day of the history's last run (the Strava archive or the activity-file table), or None."""
    p = EXPORT_DIR / "activities.csv"
    if not p.exists():
        return None
    with open(p, newline="") as fh:
        days = [datetime.strptime(r["Activity Date"], "%b %d, %Y, %I:%M:%S %p").replace(tzinfo=timezone.utc)
                for r in csv.DictReader(fh) if r["Activity Type"] == "Run"]
    return max(days).astimezone(LOCAL_TZ).date() if days else None


def run_row(a: dict) -> dict:
    """An intervals.icu activity → a row of schemas/snapshot.runs.json; missing values are left out."""
    row = {"id": a["id"], "name": a.get("name") or "Run", "start_local": a["start_date_local"][:19],
           "distance": round(a.get("distance") or 0, 1), "moving_time": int(a.get("moving_time") or a.get("elapsed_time") or 0)}
    for src, dst, conv in (("elapsed_time", "elapsed_time", int), ("total_elevation_gain", "elevation_gain", lambda x: round(x, 1)),
                           ("average_heartrate", "avg_hr", round), ("max_heartrate", "max_hr", round)):
        if a.get(src) is not None:
            row[dst] = conv(a[src])
    row["tags"] = ["Race"] if a.get("race") or a.get("sub_type") == "RACE" else []
    row["gear_id"] = (a.get("gear") or {}).get("id")
    return row


def pull_runs(api, today: date) -> tuple[list[dict], list[dict]]:
    """(run rows, the raw activities) of the window; writes the runs snapshot."""
    last = newest("runs")
    if last:
        oldest = date.fromisoformat(last["fetched"][:10]) - timedelta(days=30)
    else:
        end = history_end()
        oldest = end - timedelta(days=1) if end else today - timedelta(days=FIRST_DAYS)
    acts = [a for a in api.json("activities", oldest=oldest, newest=today) if a.get("type") in RUN_TYPES]
    from_strava = [a for a in acts if a.get("source") == "STRAVA"]
    acts = [a for a in acts if a.get("source") != "STRAVA" and a.get("start_date_local")]
    rows = sorted((run_row(a) for a in acts), key=lambda r: r["start_local"])
    if from_strava:
        print(f"intervals.icu: {len(from_strava)} runs came from Strava, which intervals.icu may not pass on: left out. "
              "Connect your watch to intervals.icu directly (Settings → Connections) to get them.")
    if rows:
        write("runs", today, {"notes": f"{len(rows)} runs since {oldest}", "runs": rows})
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
    last = newest("gear")
    if last and last["shoes"] == shoes:
        print("intervals.icu: shoes unchanged")
        return
    write("gear", today, {"notes": f"{len(shoes)} shoes", "shoes": shoes})
    print(f"intervals.icu: {len(shoes)} shoes")


def sniff(raw: bytes) -> str | None:
    """The file's kind from its bytes: FIT has '.FIT' at byte 8; TCX and GPX are XML."""
    if raw[8:12] == b".FIT":
        return ".fit"
    head = raw[:2000].decode("utf-8", "replace")
    return ".tcx" if "TrainingCenterDatabase" in head else ".gpx" if "<gpx" in head else None


def pull_files(api, rows: list[dict]):
    fit_dir = CACHE_DIR / "fit"
    fit_dir.mkdir(parents=True, exist_ok=True)
    got = missing = 0
    for r in rows:
        if any(fit_dir.glob(f"{r['id']}.*")):
            continue
        raw = api.file(r["id"])
        if raw and raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        ext = sniff(raw) if raw else None
        if not ext:
            missing += 1
            continue
        (fit_dir / f"{r['id']}{ext}").write_bytes(raw)
        got += 1
    print(f"intervals.icu: {got} run files downloaded" + (f", {missing} without a file (summary only)" if missing else ""))


def write(kind: str, today: date, body: dict):
    out = snapshots.path_for(kind, today.isoformat(), "intervals")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"source": SOURCE, "fetched": today.isoformat(), **body}, indent=1, ensure_ascii=False) + "\n")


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
        tmp = Saved(args.from_file.parent)
        tmp.json = lambda what, **q: json.loads(args.from_file.read_text()) if what == "wellness" else []
        api, caps = tmp, {"wellness"}
    elif args.from_dir:
        api = Saved(args.from_dir)
    else:
        key = os.environ.get("INTERVALS_API_KEY")
        if not key:
            sys.exit("INTERVALS_API_KEY must be set (SETUP.md → Environment)")
        api = Live(key)
    if caps & {"activities", "gear", "fit_files"}:
        if "activities" in caps:
            rows, acts = pull_runs(api, today)
        else:  # files or shoes for the runs already pulled
            last = newest("runs")
            rows, acts = (last["runs"] if last else []), []
        if "gear" in caps:
            pull_gear(api, today, acts)
        if "fit_files" in caps:
            pull_files(api, rows)
    if "wellness" in caps:
        pull_wellness(api, today, args.days)


if __name__ == "__main__":
    main()
