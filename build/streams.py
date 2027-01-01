"""Activity files → time streams: FIT (fit_lite), TCX and GPX, as {start, t, d, hr, alt} (seconds from the start,
metres, bpm, metres). Used by extract.py (the per-run stream cache) and import_files.py (summaries of a folder of
activity files)."""

import math
import xml.etree.ElementTree as ET
from datetime import datetime

import fit_lite


# ── FIT ──────────────────────────────────────────────────────────────────────

def parse_fit(raw: bytes) -> dict:
    return rows_to_stream(fit_lite.read_records(raw))


def read_rows(raw: bytes, name: str) -> tuple[list, bool]:
    """(rows, degrees) of an activity file, by its name's extension."""
    if ".fit" in name:
        return fit_lite.read_records(raw), False
    return (tcx_rows(raw) if ".tcx" in name else gpx_rows(raw)), True


# ── TCX / GPX ────────────────────────────────────────────────────────────────

def _strip_ns(root):
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _ts(text: str) -> float:
    return datetime.fromisoformat(text.strip().replace("Z", "+00:00")).timestamp()


def parse_tcx(raw: bytes) -> dict:
    return rows_to_stream(tcx_rows(raw), degrees=True)


def tcx_rows(raw: bytes) -> list:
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
    return rows


def parse_gpx(raw: bytes) -> dict:
    return rows_to_stream(gpx_rows(raw), degrees=True)


def gpx_rows(raw: bytes) -> list:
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
    return rows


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


TRACK_STEP = 5  # s between the points kept of a GPS track


def rows_to_track(rows, degrees=False) -> dict:
    """The run's route for its map (run.html): {t, lat, lon}, t on the stream's clock (rows_to_stream), one point every
    TRACK_STEP s. Empty lists without GPS (treadmill)."""
    rows = sorted((r for r in rows if r[0] is not None), key=lambda r: r[0])
    scale = 1.0 if degrees else 180 / 2 ** 31
    t, lat, lon = [], [], []
    for r in rows:
        if r[4] is None or r[5] is None or (r[4] == 0 and r[5] == 0):
            continue
        s = r[0] - rows[0][0]
        if t and s - t[-1] < TRACK_STEP:
            continue
        t.append(round(s, 1))
        lat.append(round(r[4] * scale, 5))
        lon.append(round(r[5] * scale, 5))
    return {"t": t, "lat": lat, "lon": lon}


def climb(alt) -> int | None:
    """Elevation gain (m) of an altitude series: climbs of more than 2 m between turning points, to skip GPS and
    barometer noise. None when the series has no altitude."""
    gain, last, seen = 0.0, None, False
    for a in alt or []:
        if a is None:
            continue
        seen = True
        if last is None or a < last:
            last = a
        elif a - last >= 2:
            gain, last = gain + a - last, a
    return round(gain) if seen else None
