"""Connector: Polar AccessLink → runs, each run's original file, and nightly recovery and sleep.

Polar's official API, free and self-service: the athlete makes an API client once (admin.polaraccesslink.com) and
authorises it in the browser once (`--authorize`, below), which gives an access token that doesn't expire. Plain HTTP,
so refresh.py runs this without an agent. Needs POLAR_ACCESS_TOKEN. Stdlib only, from build/:

    python3 -m sources.polar --authorize              # once: needs POLAR_CLIENT_ID and POLAR_CLIENT_SECRET; prints the
                                                      # token to save as POLAR_ACCESS_TOKEN (and registers the user)
    python3 -m sources.polar                          # everything config.json → sources asks of it
    python3 -m sources.polar --from-dir SAMPLE        # saved answers (tests, offline): exercises.json, recharge.json,
                                                      # sleep.json, files/<exerciseId>.*

**Polar keeps only the last 30 days** (exercises; 28 for nightly recharge and sleep), and only what was uploaded to
Flow after the athlete authorised the client: refresh at least monthly, and bring the older history from Polar
Flow's export or the Strava archive.

Writes, each only for the capabilities asked:
    activities  data/snapshots/runs_polar_<today>.json (ids polar-<exerciseId>; names are the time of day: Polar has none)
    fit_files   $SPORTS_CACHE_DIR/fit/polar-<exerciseId>.fit
    wellness    data/snapshots/wellness_polar_<today>.json: HRV and night heart rate (Nightly Recharge), sleep
                (stages, score). No resting heart rate.

The API (OpenAPI: https://www.polar.com/accesslink-api/swagger.yaml; server https://www.polaraccesslink.com):
OAuth2 authorization code (https://flow.polar.com/oauth2/authorization → POST https://polarremote.com/v2/oauth2/token
with basic auth client id : secret → access_token, x_user_id), then POST /v3/users {"member-id"} once (409 = already).
GET /v3/exercises (id, start_time local, start_time_utc_offset min, duration ISO 8601, distance m, heart_rate {average,
maximum}, sport, detailed_sport_info); GET /v3/exercises/{id}/fit; GET /v3/users/nightly-recharge (recharges: date,
heart_rate_variability_avg ms, heart_rate_avg); GET /v3/users/sleep (nights: date, light_sleep / deep_sleep /
rem_sleep / total_interruption_duration s, sleep_score).
"""
import argparse
import base64
import json
import os
import re
import sys
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True

from sources._common import Http, Refused, Saved, days_of, have_file, newest, row, run_name, save_file, write  # noqa: E402

REQUIRES = 1
LABEL = "Polar AccessLink"
KIND = "script"
PROVIDES = {"activities", "fit_files", "wellness"}
ENV = ["POLAR_ACCESS_TOKEN"]
COST = "free"
OFFICIAL = True
TESTED = "sample"
SETUP = """Once: sign in at admin.polaraccesslink.com with your Polar Flow account and create an API client (any name;
redirect URL http://localhost). Set its id and secret as POLAR_CLIENT_ID and POLAR_CLIENT_SECRET, then run
`python3 build/connectors.py pull polar --authorize` yourself: it opens Polar's page, you allow access, paste back the
address you land on, and it prints your POLAR_ACCESS_TOKEN to set. Polar keeps only the last 30 days: refresh at least
once a month. Runs carry no names (the time of day instead) and no shoes."""

API = "https://www.polaraccesslink.com"
SOURCE = "polar"
RUN = re.compile(r"RUNNING|^RUN", re.I)


class Api:
    def __init__(self, token: str | None = None, folder: Path | None = None):
        self.saved = Saved(folder) if folder else None
        if token:
            self.http = Http(API, {"Authorization": f"Bearer {token}", "Accept": "application/json"})

    def json(self, what: str):
        if self.saved:
            return self.saved.json(what, [] if what == "exercises" else {})
        return self.http.json({"exercises": "/v3/exercises", "recharge": "/v3/users/nightly-recharge",
                               "sleep": "/v3/users/sleep"}[what]) or ([] if what == "exercises" else {})

    def file(self, exercise_id: str) -> bytes | None:
        if self.saved:
            return self.saved.file(exercise_id)
        return self.http.request(f"/v3/exercises/{exercise_id}/fit")


def seconds(iso: str | None) -> int | None:
    """ISO 8601 duration (PT1H2M3.5S) → seconds."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?", iso or "")
    if not m:
        return None
    d, h, mi, s = (float(x) if x else 0 for x in m.groups())
    return round(d * 86400 + h * 3600 + mi * 60 + s)


def run_row(e: dict) -> dict:
    start_local = e["start_time"][:19]
    start_utc = (datetime.fromisoformat(start_local) - timedelta(minutes=e.get("start_time_utc_offset") or 0)).replace(tzinfo=timezone.utc)
    hr = e.get("heart_rate") or {}
    dur = seconds(e.get("duration"))
    return row(f"polar-{e['id']}", run_name(start_utc), start_local, e.get("distance"), dur, elapsed_time=dur,
               avg_hr=hr.get("average"), max_hr=hr.get("maximum"))


def is_run(e: dict) -> bool:
    return bool(RUN.search(e.get("detailed_sport_info") or "") or RUN.search(e.get("sport") or ""))


def pull_runs(api, today: date) -> list[dict]:
    rows = sorted((run_row(e) for e in api.json("exercises") if is_run(e) and e.get("start_time")), key=lambda r: r["start_local"])
    if rows:
        write("runs", "polar", SOURCE, today, {"notes": f"{len(rows)} runs (Polar keeps the last 30 days)", "runs": rows})
    print(f"Polar: {len(rows)} runs in the last 30 days")
    return rows


def pull_files(api, rows: list[dict]):
    got = missing = 0
    for r in rows:
        if have_file(r["id"]):
            continue
        if save_file(r["id"], api.file(r["id"].removeprefix("polar-"))):
            got += 1
        else:
            missing += 1
    print(f"Polar: {got} run files downloaded" + (f", {missing} without a file" if missing else ""))


def pull_wellness(api, today: date):
    days: dict[str, dict] = {}
    put = lambda d, k, v: days.setdefault(d, {}).__setitem__(k, round(v)) if v not in (None, 0) and d else None
    for r in api.json("recharge").get("recharges", []):
        put(r.get("date"), "hrv", r.get("heart_rate_variability_avg"))
        put(r.get("date"), "sleep_hr", r.get("heart_rate_avg"))
    for n in api.json("sleep").get("nights", []):
        d = n.get("date")
        stages = [n.get(k) or 0 for k in ("light_sleep", "deep_sleep", "rem_sleep")]
        if sum(stages):
            put(d, "sleep_min", sum(stages) / 60)
            for k, v in zip(("light_min", "deep_min", "rem_min"), stages):
                put(d, k, v / 60)
            put(d, "awake_min", (n.get("total_interruption_duration") or 0) / 60)
            put(d, "sleep_score", n.get("sleep_score"))
    out = days_of(days)
    if not out:
        print("Polar: no recovery or sleep data in the last 28 days")
        return
    write("wellness", "polar", SOURCE, today, {"notes": f"{len(out)} days, {out[0]['date']} to {out[-1]['date']}", "days": out})
    print(f"Polar: {len(out)} health days ({out[0]['date']} to {out[-1]['date']})")


def authorize():
    """Once, by the athlete: browser consent → token → register the user. Prints the token."""
    cid, secret = os.environ.get("POLAR_CLIENT_ID"), os.environ.get("POLAR_CLIENT_SECRET")
    if not cid or not secret:
        sys.exit("set POLAR_CLIENT_ID and POLAR_CLIENT_SECRET first (admin.polaraccesslink.com → your API client)")
    url = "https://flow.polar.com/oauth2/authorization?" + urllib.parse.urlencode({"response_type": "code", "client_id": cid})
    print(f"1. Open this page, sign in to Polar Flow and allow access:\n   {url}\n"
          "2. You land on your redirect address (it may show an error page: that's fine). Paste that whole address here:")
    code = urllib.parse.parse_qs(urllib.parse.urlparse(input("> ").strip()).query).get("code", [""])[0]
    if not code:
        sys.exit("no ?code= in that address")
    basic = base64.b64encode(f"{cid}:{secret}".encode()).decode()
    tok = json.loads(Http("https://polarremote.com", {"Authorization": f"Basic {basic}", "Accept": "application/json"}).request(
        "/v2/oauth2/token", data=urllib.parse.urlencode({"grant_type": "authorization_code", "code": code}).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"}))
    token = tok["access_token"]
    try:
        Http(API, {"Authorization": f"Bearer {token}", "Accept": "application/json"}).request(
            "/v3/users", data=json.dumps({"member-id": f"pacecraft-{tok.get('x_user_id', 'me')}"}).encode(),
            headers={"Content-Type": "application/json"})
    except Exception as e:  # 409: registered before; anything else is shown
        if "409" not in str(e):
            print(f"registering the user: {e}", file=sys.stderr)
    print(f"\nDone. Set this where your agent runs (never in a committed file):\n   POLAR_ACCESS_TOKEN={token}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capabilities", nargs="*", help=f"what to pull: {', '.join(sorted(PROVIDES))} (default: all)")
    ap.add_argument("--authorize", action="store_true", help="once: authorise the API client in the browser, print the token")
    ap.add_argument("--from-dir", type=Path, help="read saved answers from this folder instead of calling the API")
    args = ap.parse_args()
    if args.authorize:
        return authorize()
    caps = set(args.capabilities) or set(PROVIDES)
    if caps - PROVIDES:
        ap.error(f"Polar doesn't provide {', '.join(sorted(caps - PROVIDES))}")
    today = date.today()
    if args.from_dir:
        api = Api(folder=args.from_dir)
    elif token := os.environ.get("POLAR_ACCESS_TOKEN"):
        api = Api(token=token)
    else:
        sys.exit("POLAR_ACCESS_TOKEN must be set: python3 build/connectors.py pull polar --authorize")
    try:
        if caps & {"activities", "fit_files"}:
            last = newest("runs", SOURCE)
            rows = pull_runs(api, today) if "activities" in caps else (last["runs"] if last else [])
            if "fit_files" in caps:
                pull_files(api, rows)
        if "wellness" in caps:
            pull_wellness(api, today)
    except Refused as e:
        sys.exit(f"Polar refused the token ({e}): authorise again (connectors.py pull polar --authorize), or accept "
                 "Polar's mandatory consents in Polar Flow")


if __name__ == "__main__":
    main()
