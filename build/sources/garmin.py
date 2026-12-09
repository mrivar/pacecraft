"""Connector: Garmin Connect's Personal API → runs, each run's original file, and daily health.

Garmin's own API for individuals (since October 2026): a personal API key from Garmin Connect, exchanged for an
access token that lasts 24 hours (no refresh tokens: a new one at each pull). Plain HTTP, so refresh.py runs this
without an agent. Needs GARMIN_API_KEY. Stdlib only, from build/:

    python3 -m sources.garmin                         # everything config.json → sources asks of it
    python3 -m sources.garmin activities fit_files    # only these
    python3 -m sources.garmin --days 365              # a longer first health pull (default 180 days)
    python3 -m sources.garmin --from-dir SAMPLE       # saved answers instead of the API (tests, offline): activities.json,
                                                      # hrv.json, sleep.json, daily.json, files/<activityId>.*

Writes, each only for the capabilities asked:
    activities  data/snapshots/runs_garmin_<today>.json: runs since the last pull minus 30 days, or since the history's
                last run the first time (120 days with no history). Ids garmin-<activityId>
    fit_files   $SPORTS_CACHE_DIR/fit/garmin-<activityId>.<fit|gpx|tcx>: the original file (Garmin sends a zip)
    wellness    data/snapshots/wellness_garmin_<today>.json: HRV (last night's average, Garmin's balanced range as the
                normal range), sleep (stages, score, heart rate), resting heart rate, stress

No shoes: the Personal API has no gear endpoint (the unofficial garmin_unofficial connector has).

The API (OpenAPI spec in https://developer.garmin.com/gc-developer-program/personal/swagger-docs/; server
https://personal.connectapi.garmin.com): POST /personalapitoken-service/personal-api/personal-api-key/token with the
header `Authorization: ApiKey <key>` → an access token, then `Authorization: Bearer <token>`.
GET /activitylist-service/activities/search/activities?startDate&endDate&activityType=running&start&limit (activityId,
activityName, startTimeLocal "yyyy-MM-dd HH:mm:ss", distance m, duration, movingDuration, elapsedDuration s,
elevationGain m, averageHR, maxHR, activityType.typeKey, eventType); GET /download-service/files/activity/{id} (the
original file, zipped); GET /hrv-service/hrv/daily/{from}/{to} (hrvSummaries: calendarDate, lastNightAvg, weeklyAvg,
baseline.balancedLow / balancedUpper); GET /sleep-service/sleep/dailySleepSummariesByDate?startDate&endDate (31 days at
most: calendarDate, sleepTimeSeconds, deep / light / rem / awakeSleepSeconds, avgHeartRate, sleepScores.overall.value);
GET /usersummary-service/v2/dailysummaries?startDate&endDate (a year at most: calendarDate, heartRate.restingValue,
stress.avgLevel).
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True

from sources._common import Http, Refused, Saved, days_of, have_file, newest, row, runs_from, save_file, write  # noqa: E402

REQUIRES = 1
LABEL = "Garmin Connect (personal API)"
KIND = "script"
PROVIDES = {"activities", "fit_files", "wellness"}
ENV = ["GARMIN_API_KEY"]
COST = "free"
OFFICIAL = True
TESTED = "sample"
SETUP = """Garmin Connect on the web → your account → Personal API → Create Key: accept the terms, pick how long it lasts
(up to a year), and copy the key (it's shown only once). Set it as GARMIN_API_KEY where your agent runs. Runs, their
files, HRV, sleep and resting heart rate then come in at every refresh. Garmin emails a week before the key expires:
make a new one then. Shoes don't come through this API."""

API = "https://personal.connectapi.garmin.com"
SOURCE = "garmin"
FIRST_DAYS = 120


class Api:
    def __init__(self, key: str | None = None, folder: Path | None = None):
        self.saved = Saved(folder) if folder else None
        if key:
            body = Http(API, {"Authorization": f"ApiKey {key}"}).request(
                "/personalapitoken-service/personal-api/personal-api-key/token", data=b"")
            doc = json.loads(body or b"{}")
            token = doc.get("access_token") or doc.get("accessToken") or doc.get("token")
            if not token:
                sys.exit(f"Garmin gave no access token (answer keys: {sorted(doc)})")
            self.http = Http(API, {"Authorization": f"Bearer {token}", "Accept": "application/json"})

    def activities(self, start: date, end: date) -> list[dict]:
        if self.saved:
            return self.saved.json("activities", [])
        out, page = [], 0
        while True:
            got = self.http.json("/activitylist-service/activities/search/activities",
                                 {"startDate": start, "endDate": end, "activityType": "running", "start": page, "limit": 99}) or []
            out += got
            if len(got) < 99:
                return out
            page += 99

    def file(self, activity_id) -> bytes | None:
        if self.saved:
            return self.saved.file(str(activity_id))
        return self.http.request(f"/download-service/files/activity/{activity_id}")

    def hrv(self, start: date, end: date) -> list[dict]:
        if self.saved:
            return self.saved.json("hrv", {}).get("hrvSummaries", [])
        return (self.http.json(f"/hrv-service/hrv/daily/{start}/{end}") or {}).get("hrvSummaries", [])

    def sleep(self, start: date, end: date) -> list[dict]:
        if self.saved:
            return self.saved.json("sleep", [])
        out, d = [], start
        while d <= end:  # 31 days at most per call
            e = min(end, d + timedelta(days=30))
            out += self.http.json("/sleep-service/sleep/dailySleepSummariesByDate", {"startDate": d, "endDate": e}) or []
            d = e + timedelta(days=1)
        return out

    def daily(self, start: date, end: date) -> list[dict]:
        if self.saved:
            return self.saved.json("daily", {}).get("data", [])
        return (self.http.json("/usersummary-service/v2/dailysummaries", {"startDate": start, "endDate": end}) or {}).get("data", [])


def run_row(a: dict) -> dict:
    """A Garmin activity summary → a row of schemas/snapshot.runs.json."""
    num = lambda k, f=round: f(a[k]) if a.get(k) is not None else None
    race = (a.get("eventType") or {}).get("typeKey") == "race"
    return row(f"garmin-{a['activityId']}", a.get("activityName"), a["startTimeLocal"], a.get("distance"),
               a.get("movingDuration") or a.get("duration"), elapsed_time=num("elapsedDuration", int) or num("duration", int),
               elevation_gain=num("elevationGain", lambda x: round(x, 1)), avg_hr=num("averageHR"), max_hr=num("maxHR"),
               tags=["Race"] if race else [])


def is_run(a: dict) -> bool:
    return "run" in ((a.get("activityType") or {}).get("typeKey") or "running")


def pull_runs(api, today: date) -> list[dict]:
    oldest = runs_from(SOURCE, today, FIRST_DAYS)
    acts = [a for a in api.activities(oldest, today) if is_run(a) and a.get("startTimeLocal")]
    rows = sorted((run_row(a) for a in acts), key=lambda r: r["start_local"])
    if rows:
        write("runs", "garmin", SOURCE, today, {"notes": f"{len(rows)} runs since {oldest}", "runs": rows})
    print(f"Garmin: {len(rows)} runs since {oldest}")
    return rows


def pull_files(api, rows: list[dict]):
    got = missing = 0
    for r in rows:
        if have_file(r["id"]):
            continue
        if save_file(r["id"], api.file(r["id"].removeprefix("garmin-"))):
            got += 1
        else:
            missing += 1
    print(f"Garmin: {got} run files downloaded" + (f", {missing} without a file" if missing else ""))


def pull_wellness(api, today: date, days_back: int):
    last = newest("wellness", SOURCE)
    oldest = date.fromisoformat(last["days"][-1]["date"]) - timedelta(days=3) if last and last["days"] else today - timedelta(days=days_back)
    days: dict[str, dict] = {}
    put = lambda d, k, v: days.setdefault(d, {}).__setitem__(k, round(v)) if v not in (None, 0) and d else None
    for h in api.hrv(oldest, today):  # dates are wake-up days, as COROS's
        d, base = h.get("calendarDate"), h.get("baseline") or {}
        put(d, "hrv", h.get("lastNightAvg"))
        if h.get("lastNightAvg"):
            put(d, "hrv_lo", base.get("balancedLow"))
            put(d, "hrv_hi", base.get("balancedUpper"))
    for s in api.sleep(oldest, today):
        d = s.get("calendarDate")
        if s.get("sleepTimeSeconds"):
            put(d, "sleep_min", s["sleepTimeSeconds"] / 60)
            for src, dst in (("deepSleepSeconds", "deep_min"), ("lightSleepSeconds", "light_min"),
                             ("remSleepSeconds", "rem_min"), ("awakeSleepSeconds", "awake_min")):
                if s.get(src) is not None:
                    put(d, dst, s[src] / 60)
            put(d, "sleep_hr", s.get("avgHeartRate"))
            put(d, "sleep_score", ((s.get("sleepScores") or {}).get("overall") or {}).get("value"))
    for x in api.daily(oldest, today):
        d = x.get("calendarDate")
        put(d, "rhr", (x.get("heartRate") or {}).get("restingValue"))
        put(d, "stress", (x.get("stress") or {}).get("avgLevel"))
    out = days_of(days)
    if not out:
        print("Garmin: no health days with data in that range")
        return
    write("wellness", "garmin", SOURCE, today, {"notes": f"{len(out)} days, {out[0]['date']} to {out[-1]['date']}", "days": out})
    print(f"Garmin: {len(out)} health days ({out[0]['date']} to {out[-1]['date']})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capabilities", nargs="*", help=f"what to pull: {', '.join(sorted(PROVIDES))} (default: all)")
    ap.add_argument("--days", type=int, default=180, help="first health pull: how many days back (default 180)")
    ap.add_argument("--from-dir", type=Path, help="read saved answers from this folder instead of calling the API")
    args = ap.parse_args()
    caps = set(args.capabilities) or set(PROVIDES)
    if caps - PROVIDES:
        ap.error(f"Garmin's personal API doesn't provide {', '.join(sorted(caps - PROVIDES))}")
    today = date.today()
    try:
        if args.from_dir:
            api = Api(folder=args.from_dir)
        elif key := os.environ.get("GARMIN_API_KEY"):
            api = Api(key=key)
        else:
            sys.exit("GARMIN_API_KEY must be set (Garmin Connect → Personal API → Create Key)")
        if caps & {"activities", "fit_files"}:
            last = newest("runs", SOURCE)
            rows = pull_runs(api, today) if "activities" in caps else (last["runs"] if last else [])
            if "fit_files" in caps:
                pull_files(api, rows)
        if "wellness" in caps:
            pull_wellness(api, today, args.days)
    except Refused as e:
        sys.exit(f"Garmin refused the key ({e}): it may have expired. Make a new one (Garmin Connect → Personal API) and set GARMIN_API_KEY")


if __name__ == "__main__":
    main()
