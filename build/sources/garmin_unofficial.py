"""Connector (UNOFFICIAL): Garmin Connect through the community library `garminconnect` → runs, files and shoes.

Opt-in. It signs in as you, with your Garmin password, through the endpoints Garmin's own phone app uses: not an API
Garmin offers for this, so it can stop working when Garmin changes its sign-in (it did in March 2026), and Garmin's
terms don't sanction it. Prefer the official `garmin` connector (Garmin's personal API); this one adds what that lacks:
your shoes. Needs `pip install garminconnect` (the engine itself is stdlib only). From build/:

    python3 -m sources.garmin_unofficial --login     # once, by you: email, password (and a code with two-factor sign-in);
                                                     # tokens are saved in ~/.garminconnect (or GARMINTOKENS), not here
    python3 -m sources.garmin_unofficial             # everything config.json → sources asks of it

Writes runs_garmin_unofficial_<today>.json (ids garmin-<activityId>, so the official connector's copy of a run is the
same run), $SPORTS_CACHE_DIR/fit/garmin-<id>.<ext>, and gear_garmin_unofficial_<today>.json (shoes; distance from
each shoe's stats).

The library (python-garminconnect 0.3.x): Garmin().login(tokenstore) · get_activities_by_date(start, end, "running") ·
download_activity(id, dl_fmt=Garmin.ActivityDownloadFormat.ORIGINAL) (a zip) · get_gear(profile_id) (uuid,
displayName, customMakeModel, gearTypeName, gearStatusName, dateBegin, dateEnd) · get_gear_stats(uuid) (totalDistance m)
· get_activity_gear(activity_id). Its gear fields aren't documented: read defensively.
"""
import argparse
import getpass
import os
import sys
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True

from sources._common import have_file, newest, row, runs_from, save_file, write  # noqa: E402

REQUIRES = 1
LABEL = "Garmin Connect (unofficial, with your password)"
KIND = "script"
PROVIDES = {"activities", "fit_files", "gear"}
PACKAGES = ["garminconnect"]
COST = "free"
OFFICIAL = False
TESTED = "sample"
SETUP = """Unofficial: it signs in with your Garmin password through the phone app's sign-in, which Garmin doesn't offer for
this and may change at any time. Use it only for what the official Garmin connector lacks (your shoes). Install it with
`pip install garminconnect`, then sign in once yourself: `python3 build/connectors.py pull garmin_unofficial --login`.
Your password isn't stored; the sign-in tokens are kept in ~/.garminconnect."""

SOURCE = "garmin_unofficial"
TOKENS = os.path.expanduser(os.environ.get("GARMINTOKENS") or "~/.garminconnect")


def client(login: bool = False):
    try:
        from garminconnect import Garmin
    except ImportError:
        sys.exit("this connector needs the garminconnect package: pip install garminconnect")
    if login:
        g = Garmin(input("Garmin email: ").strip(), getpass.getpass("Garmin password (not stored): "),
                   prompt_mfa=lambda: input("Two-factor code: ").strip())
    else:
        if not Path(TOKENS).exists():
            sys.exit("not signed in: python3 build/connectors.py pull garmin_unofficial --login (once, yourself)")
        g = Garmin()
    g.login(TOKENS)
    return g


def run_row(a: dict, shoe: str | None) -> dict:
    num = lambda k, f=round: f(a[k]) if a.get(k) is not None else None
    race = (a.get("eventType") or {}).get("typeKey") == "race"
    return row(f"garmin-{a['activityId']}", a.get("activityName"), a["startTimeLocal"], a.get("distance"),
               a.get("movingDuration") or a.get("duration"), elapsed_time=num("elapsedDuration", int) or num("duration", int),
               elevation_gain=num("elevationGain", lambda x: round(x, 1)), avg_hr=num("averageHR"), max_hr=num("maxHR"),
               tags=["Race"] if race else [], gear_id=shoe)


def shoe_of(g, activity_id) -> str | None:
    try:
        gear = g.get_activity_gear(activity_id) or []
    except Exception:  # noqa: BLE001: a run without gear, or the endpoint changed: no shoe
        return None
    gear = gear if isinstance(gear, list) else [gear]
    return next((str(x.get("uuid")) for x in gear if "shoe" in str(x.get("gearTypeName", "")).lower() and x.get("uuid")), None)


def pull(g, caps: set, today: date):
    rows = []
    if "activities" in caps:
        oldest = runs_from(SOURCE, today)
        acts = [a for a in g.get_activities_by_date(oldest.isoformat(), today.isoformat(), "running") if a.get("startTimeLocal")]
        rows = sorted((run_row(a, shoe_of(g, a["activityId"]) if "gear" in caps else None) for a in acts), key=lambda r: r["start_local"])
        if rows:
            write("runs", "garmin_unofficial", SOURCE, today, {"notes": f"{len(rows)} runs since {oldest}", "runs": rows})
        print(f"Garmin (unofficial): {len(rows)} runs since {oldest}")
    elif last := newest("runs", SOURCE):
        rows = last["runs"]
    if "fit_files" in caps:
        got = 0
        for r in rows:
            if not have_file(r["id"]):
                got += save_file(r["id"], g.download_activity(r["id"].removeprefix("garmin-"), dl_fmt=g.ActivityDownloadFormat.ORIGINAL))
        print(f"Garmin (unofficial): {got} run files downloaded")
    if "gear" in caps:
        profile = getattr(g, "profile_id", None) or (g.get_user_profile() or {}).get("id")
        shoes = []
        for x in g.get_gear(profile) or []:
            if "shoe" not in str(x.get("gearTypeName", "")).lower():
                continue
            stats = g.get_gear_stats(x["uuid"]) or {}
            s = {"id": str(x["uuid"]), "name": x.get("displayName") or x.get("customMakeModel") or "Shoes",
                 "retired": str(x.get("gearStatusName", "")).lower() == "retired", "total_m": round(stats.get("totalDistance") or 0)}
            if x.get("customMakeModel") and x.get("displayName"):
                s["model"] = x["customMakeModel"]
            for src, dst in (("dateBegin", "bought"), ("dateEnd", "retired_on")):
                if isinstance(x.get(src), str) and x[src][:4].isdigit():
                    s[dst] = x[src][:10]
            shoes.append(s)
        shoes.sort(key=lambda s: s["id"])
        last = newest("gear", SOURCE)
        if not last or last["shoes"] != shoes:
            write("gear", "garmin_unofficial", SOURCE, today, {"notes": f"{len(shoes)} shoes", "shoes": shoes})
        print(f"Garmin (unofficial): {len(shoes)} shoes")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capabilities", nargs="*", help=f"what to pull: {', '.join(sorted(PROVIDES))} (default: all)")
    ap.add_argument("--login", action="store_true", help="once, yourself: sign in with email and password, save the tokens")
    args = ap.parse_args()
    if args.login:
        client(login=True)
        print(f"Signed in; tokens saved in {TOKENS}. Your password wasn't stored.")
        return
    caps = set(args.capabilities) or set(PROVIDES)
    if caps - PROVIDES:
        ap.error(f"this connector doesn't provide {', '.join(sorted(caps - PROVIDES))}")
    pull(client(), caps, date.today())


if __name__ == "__main__":
    main()
