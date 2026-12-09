"""A folder of activity files → the same table a Strava archive has, so everything after works without Strava.

Put FIT, GPX or TCX files (gzipped or not, loose or inside zips, zips inside zips included: Garmin's data export
as it comes) anywhere under `activity-files/` in the project folder (or ACTIVITY_FILES_DIR). This writes:

    activity-files/activities.csv          one row per run, in the Strava archive's columns and units
    activity-files/.imported/<id>.<ext>.gz  each run's file, which extract.py reads like an archive member
    activity-files/.imported/index.json     what was already read, so later runs only look at new files

config.py uses this folder as the archive when there is no Strava archive in `strava-export/`; refresh.py runs this
first. Stdlib only:

    python3 import_files.py               # new files only
    python3 import_files.py --rebuild     # read everything again
    python3 import_files.py --assume-run  # GPX files that don't say their sport count as runs

Only runs are kept (FIT sport 1; TCX Sport "Running" or "run"; GPX type running / run / 9). Ids are `file-<UTC start>`;
names are Strava's defaults ("Morning Run"), so run types come from heart rate and structure, not names
(docs/integrations.md → Without Strava). The same run in two files (a re-upload, FIT and GPX) is kept once,
FIT first. Summaries come from the FIT session when there is one, else from the track.
"""
import argparse
import csv
import gzip
import io
import json
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True

import fit_lite  # noqa: E402
from config import LOCAL_TZ, ROOT  # noqa: E402
from streams import climb, parse_fit, parse_gpx, parse_tcx  # noqa: E402

FILES = Path(os.environ.get("ACTIVITY_FILES_DIR") or ROOT / "activity-files").resolve()
OUT = FILES / ".imported"
EXTS = (".fit", ".gpx", ".tcx")
COLUMNS = ["Activity ID", "Activity Date", "Activity Name", "Activity Type", "Elapsed Time", "Moving Time", "Distance",
           "Elevation Gain", "Average Heart Rate", "Max Heart Rate", "Relative Effort", "Average Grade Adjusted Pace",
           "Activity Gear", "Filename"]
SAME_RUN_S = 60  # two files starting within this many seconds are the same run
GPX_RUN = {"running", "run", "9", "trail_running", "treadmill_running"}


def kind(name: str) -> str | None:
    n = name.lower()
    n = n[:-3] if n.endswith(".gz") else n
    return next((e for e in EXTS if n.endswith(e)), None)


def files_in(folder: Path):
    """(key, name, bytes) of every activity file under folder; a zip comes as (key, name, None), opened by the caller."""
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or OUT in p.parents or p.name == "activities.csv":
            continue
        key = f"{p.relative_to(folder)}|{p.stat().st_size}"
        if p.suffix.lower() == ".zip":
            yield key, p.name, None  # opened by the caller only if this zip wasn't read before
        elif kind(p.name):
            yield key, p.name, p.read_bytes()


def sport_of(k: str, raw: bytes) -> tuple[str, dict | None]:
    """("run" | "other:<sport>" | "unknown", the FIT session or None)."""
    if k == ".fit":
        s = fit_lite.read_session(raw)
        if not s:
            return "unknown", None
        return ("run" if s["sport"] == 1 else f"other:fit-{s['sport']}"), s
    head = raw[:4000].decode("utf-8", "replace")
    if k == ".tcx":
        i = head.find('Sport="')
        sp = head[i + 7:head.find('"', i + 7)] if i >= 0 else ""
        return ("run" if sp.lower() in ("running", "run") else f"other:{sp}" if sp else "unknown"), None
    i = head.find("<type>")
    sp = head[i + 6:head.find("</type>", i)].strip().lower() if i >= 0 else ""
    return ("run" if sp in GPX_RUN else f"other:{sp}" if sp else "unknown"), None


def summary(k: str, raw: bytes, session: dict | None) -> dict | None:
    """Start (unix) and the Strava columns' values from the FIT session, filled from the track where missing."""
    stream = {".fit": parse_fit, ".tcx": parse_tcx, ".gpx": parse_gpx}[k](raw)
    if not stream or not stream.get("t"):
        return None
    t, d, hr, alt = stream["t"], stream.get("d") or [], stream.get("hr") or [], stream.get("alt") or []
    moving = 0.0
    for i in range(1, len(t)):
        dt = t[i] - t[i - 1]
        if d and d[i] is not None and d[i - 1] is not None and 0 < dt <= 30 and (d[i] - d[i - 1]) / dt >= 0.5:
            moving += dt
    hrs = [h for h in hr if h]
    gain = climb(alt) or 0
    s = session or {}
    return {"start": s.get("start") or stream["start"],
            "elapsed": s.get("elapsed") or t[-1], "moving": s.get("timer") or moving,
            "dist": s.get("dist") or next((x for x in reversed(d) if x is not None), None),
            "gain": s.get("ascent") if s.get("ascent") is not None else round(gain),
            "avg_hr": s.get("avg_hr") or (round(sum(hrs) / len(hrs)) if hrs else None),
            "max_hr": s.get("max_hr") or (max(hrs) if hrs else None)}


def read_run(name: str, raw: bytes, assume_run: bool = False):
    """One activity file → (status, ext, raw bytes ungzipped, summary). status: "run", "unknown", "other:<sport>",
    "empty" or "error: …"; the summary only for a run. Also used by the folder connector (sources/folder.py)."""
    k = kind(name)
    if name.lower().endswith(".gz"):
        raw = gzip.decompress(raw)
    try:
        sp, session = sport_of(k, raw)
        if sp == "unknown" and assume_run and k == ".gpx":
            sp = "run"
        if sp != "run":
            return sp, k, raw, None
        s = summary(k, raw, session)
    except Exception as exc:  # one bad file must not stop the import
        return f"error: {exc!r}"[:100], k, raw, None
    return ("run" if s else "empty"), k, raw, s


def run_name(start_utc: datetime) -> str:
    h = start_utc.astimezone(LOCAL_TZ).hour
    part = "Morning" if 5 <= h < 11 else "Lunch" if h < 14 else "Afternoon" if h < 18 else "Evening" if h < 22 else "Night"
    return f"{part} Run"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rebuild", action="store_true", help="forget what was read before")
    ap.add_argument("--assume-run", action="store_true", help="GPX files without a sport count as runs")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)  # no folder yet: an empty table, until the history arrives
    idx_path = OUT / "index.json"
    idx = {"seen": {}, "runs": {}} if args.rebuild or not idx_path.exists() else json.loads(idx_path.read_text())
    seen, runs = idx["seen"], idx["runs"]
    counts = {"new": 0, "duplicate": 0, "other sports": 0, "unknown sport": 0, "unreadable": 0}

    def take(key, name, raw):
        status, k, raw, s = read_run(name, raw, args.assume_run)
        if status != "run":
            seen[key] = status
            counts["unreadable" if status.startswith(("error", "empty")) else "unknown sport" if status == "unknown"
                   else "other sports"] += 1
            return
        dup = next((rid for rid, r in runs.items() if abs(r["start"] - s["start"]) <= SAME_RUN_S), None)
        if dup and (runs[dup]["ext"] == ".fit" or k != ".fit"):
            seen[key] = f"same as {dup}"
            counts["duplicate"] += 1
            return
        start = datetime.fromtimestamp(s["start"], timezone.utc)
        rid = dup or f"file-{start:%Y%m%dT%H%M%S}"
        (OUT / f"{rid}{k}.gz").write_bytes(gzip.compress(raw))
        if dup and runs[dup]["ext"] != k:
            (OUT / f"{dup}{runs[dup]['ext']}.gz").unlink(missing_ok=True)
        runs[rid] = {**s, "ext": k, "name": run_name(start), "from": key}
        seen[key] = rid
        counts["new"] += 1

    for key, name, raw in files_in(FILES):
        if key in seen:
            continue
        if raw is None:  # a zip: read its members, then remember the zip itself
            with open(FILES / key.rsplit("|", 1)[0], "rb") as fh:
                data = fh.read()
            def members(k, d):
                with zipfile.ZipFile(io.BytesIO(d)) as z:
                    for m in z.infolist():
                        if m.is_dir():
                            continue
                        if m.filename.lower().endswith(".zip"):
                            yield from members(f"{k}::{m.filename}", z.read(m))
                        elif kind(m.filename):
                            yield f"{k}::{m.filename}|{m.file_size}", m.filename, z.read(m)
            try:
                for mkey, mname, mraw in members(key, data):
                    if mkey not in seen:
                        take(mkey, mname, mraw)
                seen[key] = "zip"
            except zipfile.BadZipFile:
                seen[key] = "error: not a zip"
                counts["unreadable"] += 1
            continue
        take(key, name, raw)

    with open(FILES / "activities.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        for rid, r in sorted(runs.items(), key=lambda x: x[1]["start"]):
            start = datetime.fromtimestamp(r["start"], timezone.utc)
            num = lambda v, nd=1: "" if v is None else str(round(v)) if nd == 0 else str(round(v, nd))
            w.writerow([rid, start.strftime("%b %d, %Y, %I:%M:%S %p"), r["name"], "Run", num(r["elapsed"], 0), num(r["moving"], 0),
                        num(r["dist"]), num(r["gain"], 0), num(r["avg_hr"], 0), num(r["max_hr"], 0), "", "", "",
                        f".imported/{rid}{r['ext']}.gz"])
    idx_path.write_text(json.dumps(idx, separators=(",", ":")))
    news = ", ".join(f"{v} {k}" for k, v in counts.items() if v)
    print(f"activity files: {len(runs)} runs in all; " + (f"this time {news}" if news else "nothing new"))
    if counts["unknown sport"]:
        print("  files that don't say their sport were left out; GPX ones count with --assume-run")


if __name__ == "__main__":
    main()
