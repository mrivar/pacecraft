"""Extract per-run streams from the Strava bulk export into a normalized cache.

Every run in activities.csv that has a FIT/TCX/GPX file becomes
$SPORTS_CACHE_DIR/streams/<strava_id>.json.gz with 1 Hz-ish arrays:
    t   seconds since start
    d   cumulative distance (m)       may be null if the file has none
    hr  heart rate (bpm)              may be null
    alt altitude (m)                  may be null

Runs newer than the export are fetched as original FIT files through the COROS
MCP (queryActivityFitFileDownloadUrls) and saved as
$SPORTS_CACHE_DIR/fit/<strava_id>.fit; they are extracted the same way, so
everything downstream reads a single cache.

Non-run activities used for the load balance (football) are downloaded the same
way into $SPORTS_CACHE_DIR/fit_other/<coros_labelId>.fit and extracted to
$SPORTS_CACHE_DIR/streams_other/<coros_labelId>.json.gz.

Runs whose recording has no altitude (older watch/phone files) can get it from Strava's own altitude series
(elevation-map based), pulled once by Claude with the Strava MCP get_activity_streams (distance + altitude)
into $SPORTS_CACHE_DIR/alt_strava/<strava_id>.json {source, d, alt}; apply_alt_patches() fills the stream's
alt by distance. Only streams without altitude (none, or a flat line) are touched.

Stdlib only (FIT decoding lives in fit_lite.py). Run with:
    python3 extract.py [--force]
"""

import csv
import gzip
import json
import math
import os
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import fit_lite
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


# ── FIT ──────────────────────────────────────────────────────────────────────

def parse_fit(raw: bytes) -> dict:
    return rows_to_stream(fit_lite.read_records(raw))


# ── TCX / GPX ────────────────────────────────────────────────────────────────

def _strip_ns(root):
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _ts(text: str) -> float:
    return datetime.fromisoformat(text.strip().replace("Z", "+00:00")).timestamp()


def parse_tcx(raw: bytes) -> dict:
    root = _strip_ns(ET.fromstring(raw.strip()))
    rows = []
    for tp in root.iter("Trackpoint"):
        t = tp.findtext("Time")
        if not t:
            continue
        d = tp.findtext("DistanceMeters")
        hr = tp.findtext("HeartRateBpm/Value")
        alt = tp.findtext("AltitudeMeters")
        lat = tp.findtext("Position/LatitudeDegrees")
        lon = tp.findtext("Position/LongitudeDegrees")
        rows.append((_ts(t), float(d) if d else None, int(float(hr)) if hr else None,
                     float(alt) if alt else None,
                     float(lat) if lat else None, float(lon) if lon else None))
    return rows_to_stream(rows, degrees=True)


def parse_gpx(raw: bytes) -> dict:
    root = _strip_ns(ET.fromstring(raw.strip()))
    rows = []
    for pt in root.iter("trkpt"):
        t = pt.findtext("time")
        if not t:
            continue
        hr = pt.findtext("extensions/TrackPointExtension/hr")
        ele = pt.findtext("ele")
        rows.append((_ts(t), None, int(hr) if hr else None, float(ele) if ele else None,
                     float(pt.get("lat")), float(pt.get("lon"))))
    return rows_to_stream(rows, degrees=True)


# ── Normalization ────────────────────────────────────────────────────────────

def _haversine(lat1, lon1, lat2, lon2) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def rows_to_stream(rows, degrees=False) -> dict:
    """rows: (unix_ts, distance, hr, alt, lat, lon). Lat/lon are FIT semicircles
    unless degrees=True; they are only used to rebuild distance when missing."""
    rows = sorted((r for r in rows if r[0] is not None), key=lambda r: r[0])
    if not rows:
        return {}
    t0 = rows[0][0]
    t = [round(r[0] - t0, 1) for r in rows]
    d = [r[1] for r in rows]
    hr = [r[2] if r[2] and 30 < r[2] < 230 else None for r in rows]
    alt = [r[3] for r in rows]

    if sum(x is not None for x in d) < len(rows) * 0.5:
        scale = 1.0 if degrees else 180 / 2 ** 31
        d, acc, prev = [], 0.0, None
        for r in rows:
            if r[4] is not None and r[5] is not None:
                cur = (r[4] * scale, r[5] * scale)
                if prev:
                    acc += _haversine(*prev, *cur)
                prev = cur
            d.append(round(acc, 1))
        if acc == 0:
            d = [None] * len(rows)

    def clean(xs, nd=1):
        return [round(x, nd) if isinstance(x, float) else x for x in xs] \
            if any(x is not None for x in xs) else None

    return {"start": t0, "t": t, "d": clean(d), "hr": clean(hr), "alt": clean(alt)}


# ── Driver ───────────────────────────────────────────────────────────────────

def extract_one(job):
    activity_id, member, out_dir = job
    out = out_dir / f"{activity_id}.json.gz"
    if Path(member).is_absolute():  # a COROS FIT download, not an export member
        raw = Path(member).read_bytes()
        source = "coros_fit"
    else:
        with ExportFiles(EXPORT_DIR) as zf:
            raw = zf.read(member)
        source = "strava_export"
    if member.endswith(".gz"):
        raw = gzip.decompress(raw)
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
        for fit in sorted(fit_dir.glob("*.fit")):
            if force or not (out_dir / f"{fit.stem}.json.gz").exists():
                jobs.append((fit.stem, str(fit), out_dir))
    print(f"{len(runs)} export runs with files, {len(jobs)} to extract")
    with ProcessPoolExecutor() as pool:
        for i, (aid, status) in enumerate(pool.map(extract_one, jobs), 1):
            if status.startswith("error") or i % 25 == 0 or i == len(jobs):
                print(f"[{i}/{len(jobs)}] {aid}: {status}", flush=True)
    apply_alt_patches()


if __name__ == "__main__":
    main()
