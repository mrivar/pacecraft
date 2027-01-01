"""Extract per-run streams from the Strava bulk export into a normalized cache.

Every run in activities.csv that has a FIT/TCX/GPX file becomes
$SPORTS_CACHE_DIR/streams/<strava_id>.json.gz with 1 Hz-ish arrays:
    t   seconds since start
    d   cumulative distance (m)       may be null if the file has none
    hr  heart rate (bpm)              may be null
    alt altitude (m)                  may be null

Runs newer than the export come as their original files from a connector
(the COROS MCP, intervals.icu, a folder: build/sources/), saved as
$SPORTS_CACHE_DIR/fit/<run id>.<fit|gpx|tcx>; they are extracted the same way, so
everything downstream reads a single cache.

Non-run activities used for the load balance (football) are downloaded the same
way into $SPORTS_CACHE_DIR/fit_other/<coros_labelId>.fit and extracted to
$SPORTS_CACHE_DIR/streams_other/<coros_labelId>.json.gz.

Runs whose recording has no altitude (older watch/phone files) can get it from Strava's own altitude series
(elevation-map based), pulled once by Claude with the Strava MCP get_activity_streams (distance + altitude)
into $SPORTS_CACHE_DIR/alt_strava/<strava_id>.json {source, d, alt}; apply_alt_patches() fills the stream's
alt by distance. Only streams without altitude (none, or a flat line) are touched.

Each run's route (one point every few seconds) goes to $SPORTS_CACHE_DIR/tracks/<run id>.json, for the map on its page
(run.html); empty for a run without GPS.

Stdlib only (FIT decoding lives in fit_lite.py). Run with:
    python3 extract.py [--force]
"""

import csv
import gzip
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from streams import parse_fit, parse_gpx, parse_tcx, read_rows, rows_to_track
from config import CACHE_DIR, EXPORT_DIR, require_export
from strava_export import ExportFiles


def env_path(name: str) -> Path:
    """STRAVA_EXPORT_DIR / SPORTS_CACHE_DIR, or their defaults in the project folder (config.py)."""
    if name == "STRAVA_EXPORT_DIR":
        require_export()
        return EXPORT_DIR
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR


EXPORT_DIR = env_path("STRAVA_EXPORT_DIR")
CACHE_DIR = env_path("SPORTS_CACHE_DIR") / "streams"


# ── Driver ───────────────────────────────────────────────────────────────────

def read_member(member):
    """(bytes, source) of an activity file: a connector's download (absolute path) or an export member."""
    if Path(member).is_absolute():  # a connector's download (COROS, intervals.icu, a folder), not an export member
        raw = Path(member).read_bytes()
        source = "watch_file"
    else:
        with ExportFiles(EXPORT_DIR) as zf:
            raw = zf.read(member)
        source = "strava_export"
    return gzip.decompress(raw) if member.endswith(".gz") else raw, source


def extract_track(job):
    activity_id, member, out_dir = job
    try:
        raw, _ = read_member(member)
        track = rows_to_track(*read_rows(raw, member))
    except Exception as exc:  # no map for this run; tried again at the next refresh
        return activity_id, f"error: {exc!r}"[:120]
    (out_dir / f"{activity_id}.json").write_text(json.dumps(track, separators=(",", ":")))
    return activity_id, f"{len(track['t'])} pts"


def extract_one(job):
    activity_id, member, out_dir = job
    out = out_dir / f"{activity_id}.json.gz"
    raw, source = read_member(member)
    try:
        if ".fit" in member:
            stream = parse_fit(raw)
        elif ".tcx" in member:
            stream = parse_tcx(raw)
        else:
            stream = parse_gpx(raw)
    except Exception as exc:  # one bad file must not stop the batch
        return activity_id, f"error: {exc!r}"[:120]
    stream["source"] = source
    with gzip.open(out, "wt") as f:
        json.dump(stream, f, separators=(",", ":"))
    return activity_id, f"{len(stream.get('t', []))} pts"


def apply_alt_patches():
    """Fill alt from $SPORTS_CACHE_DIR/alt_strava/<id>.json (Strava's distance/altitude series) in streams that have none."""
    done = 0
    for patch in sorted((CACHE_DIR.parent / "alt_strava").glob("*.json")):
        out = CACHE_DIR / f"{patch.stem}.json.gz"
        if not out.exists():
            continue
        stream = json.load(gzip.open(out))
        known = [a for a in stream.get("alt") or [] if a is not None]
        if known and max(known) - min(known) >= 1:  # real altitude; a flat line (some export files: 39 runs) counts as none
            continue
        p = json.loads(patch.read_text())
        pd, pa = p["d"], p["alt"]
        alt, j = [], 0
        for d in stream["d"]:
            if d is None:
                alt.append(None)
                continue
            while j < len(pd) - 2 and pd[j + 1] < d:
                j += 1
            d0, d1 = pd[j], pd[j + 1]
            f = 0.0 if d1 == d0 else min(1.0, max(0.0, (d - d0) / (d1 - d0)))
            alt.append(round(pa[j] + f * (pa[j + 1] - pa[j]), 1))
        stream["alt"], stream["alt_source"] = alt, p.get("source", "strava")
        with gzip.open(out, "wt") as f_:
            json.dump(stream, f_, separators=(",", ":"))
        done += 1
    if done:
        print(f"altitude filled from Strava for {done} streams")


def main():
    force = "--force" in sys.argv
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(EXPORT_DIR / "activities.csv", newline="") as f:
        runs = [r for r in csv.DictReader(f) if r["Activity Type"] == "Run" and r["Filename"]]
    jobs = []
    for r in runs:
        aid = r["Activity ID"]
        if force or not (CACHE_DIR / f"{aid}.json.gz").exists():
            jobs.append((aid, r["Filename"], CACHE_DIR))
    other_dir = CACHE_DIR.parent / "streams_other"
    other_dir.mkdir(exist_ok=True)
    for fit_dir, out_dir in ((CACHE_DIR.parent / "fit", CACHE_DIR), (CACHE_DIR.parent / "fit_other", other_dir)):
        for fit in sorted(p for ext in ("*.fit", "*.gpx", "*.tcx") for p in fit_dir.glob(ext)):
            if force or not (out_dir / f"{fit.stem}.json.gz").exists():
                jobs.append((fit.stem, str(fit), out_dir))
    print(f"{len(runs)} export runs with files, {len(jobs)} to extract")
    with ProcessPoolExecutor() as pool:
        for i, (aid, status) in enumerate(pool.map(extract_one, jobs), 1):
            if status.startswith("error") or i % 25 == 0 or i == len(jobs):
                print(f"[{i}/{len(jobs)}] {aid}: {status}", flush=True)
    apply_alt_patches()
    tracks = CACHE_DIR.parent / "tracks"
    tracks.mkdir(exist_ok=True)
    files = {r["Activity ID"]: r["Filename"] for r in runs}
    files |= {p.stem: str(p) for ext in ("*.fit", "*.gpx", "*.tcx") for p in sorted((CACHE_DIR.parent / "fit").glob(ext))}
    todo = [(i, f, tracks) for i, f in files.items() if force or not (tracks / f"{i}.json").exists()]
    if todo:
        with ProcessPoolExecutor() as pool:
            done = list(pool.map(extract_track, todo))
        bad = [f"{i} ({s})" for i, s in done if s.startswith("error")]
        print(f"routes for the run maps: {len(done) - len(bad)} of {len(done)}" + (f"; failed: {', '.join(bad[:5])}" if bad else ""))


if __name__ == "__main__":
    main()
