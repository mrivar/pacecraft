"""Per-run metrics → data/runs.json; gym sessions (strength_log.py) → data/strength.json.

Reads the Strava export CSV, the post-export Strava snapshot(s) in data/snapshots/,
and the stream cache written by extract.py. Stdlib only:
    python3 metrics.py

Definitions (also documented in the README):
- grid: streams are resampled to a 5 s grid; speed = distance change over a 30 s
  centred window; a point is "moving" if speed > 1.2 m/s and no recording gap > 20 s.
- zones / zones_strava: seconds of moving time per HR zone (ZONES / STRAVA_ZONES below). Missing, like load, on a run without HR.
- steady pairs: points after the first 8 min whose 120 s trailing window is all
  moving with speed CV < 6 % (and |grade| < 3 % when altitude exists). Each pair is
  (mean speed of trailing 60 s, HR). Sampled every 15 s.
- hr_at_pace: median HR of steady pairs within ±4.5 % of each reference pace, each moved
  onto that pace along the pooled between-run slope (see pooled_slope).
- v150: speed at the reference HR (config.json → hr.ref, REF_HR; 150 when this was written, hence the name) from
  steady pairs with HR within REF_BAND of it, moved onto REF_HR
  along the pooled between-run HR/speed slope (see pooled_slope). v150_min = minutes of steady running in that band
  (one pair per 15 s); under V150_ROUGH_MIN, v150_rough = true (checked 2026-11-05 on 27 runs since 2023: under 10 min
  they sat a median 35 s/km from the runs within ±30 days, 57% more than 30 s off; 10 min or more: 19 s/km, 23%).
- decoupling: steady runs, measured after a 10 min warm-up with strides (stride_mask) left out, from 10 min measured;
  under 30 min (≈ a plain 40-min run) decoupling_rough = true. EF = speed/HR on each half of that time; decoupling = (EF1 − EF2) / EF1 · 100.
  drift_halves = [[speed, HR], [speed, HR]] of the two halves (mean m/s and bpm).
- climb_vam / climb_s / climb_m: metres per hour on 200 m stretches rising >= 4% (runs with altitude).
- laps: for runs with a rep_trace and a COROS FIT, the watch's laps [offset s, timer s, distance m, avg HR, max HR] (watch_laps()).
- rep_hrr: for runs with laps, HR recovery between reps: how far HR falls HRR_S s after each rep, while jogging
  (rep_recovery(); main-set median drop and the last rep's fade).
- rep_trace: tempo/interval runs and races since REP_TRACE_FROM, every 15 s [elapsed s, distance m, HR, altitude m]; build.py finds
  the reps in it (quality_execution) and checks a race plan's HR cap (race_execution).
- best efforts: fastest elapsed time over each distance anywhere inside a run.
- load / load_split: Banister TRIMP summed over every 5 s point with HR (recording
  gaps excluded), split into low aerobic (HR <= LT1), high aerobic (LT1 < HR < LTHR)
  and anaerobic. Anaerobic = 30 s speed >= ANAEROBIC_SPEED (scored at HR_MAX, since
  HR lags behind short repeats), or HR >= LTHR unless pace is slower than
  DRIFT_SPEED (then it is cardiac drift on an easy run, counted as high aerobic).
  Checked against COROS on 31 activities (2026): total load r = 0.97 (COROS units
  ≈ 1.9 × TRIMP), aerobic r = 0.87, anaerobic r = 0.57. Football (no usable speed)
  uses the HR rules only; it is in data/activities.json.
- type: race (name "<n>K ..." or Strava Race tag) > long (>= 75 min, or "long" in the
  name and >= 60 min; hard/progressive long runs stay long) > easy (easy/recovery/z2/
  shakeout/strides/... in the name) > intervals (repeats/sprints/series/400s/...) >
  tempo (tempo/threshold/speedy/progressive) > easy. Names only: GPS on the older
  export streams is too noisy to find reps reliably. data/run_types.json overrides it.
  An easy run with < EASY_SHARE of its HR time at or below LT1 becomes "steady"
  (at least 5 min of HR needed; without HR it stays easy).
- strength: Hevy workouts (hevy.py cache), working sets only (warm-ups left out). A session is a leg session when at
  least LEG_SHARE of its working sets are exercises whose primary muscle group is in LEG_MUSCLES (Hevy's templates),
  or its title names legs and it has at least LEG_MIN_SETS such sets (is_leg_session).
  Each exercise gets a movement pattern from its name (PATTERNS), each pattern a region (legs/push/pull/core); the
  session's focus comes from the routine name when it names one area (two or more: mixed; FOCUS_BY_NAME), else from the sets (session_focus);
  focus_share = the named area's share of the sets, so a named day that was mostly something else can be flagged. HR: the watch's strength recording
  (Strava export, then data/snapshots/coros_other_*.json) that overlaps the Hevy workout. Hevy wins for sets and weights.
  watch: from the COROS FIT ($SPORTS_CACHE_DIR/fit_strength/<labelId>.fit, set messages + HR): work and rest per set,
  peak HR per set (to SET_HR_LAG s after it), HR drop HRR_S s into the rest, and the session's TRIMP load (HR rules
  only, as football). Watch sets are paired with Hevy's in order when the counts match; each exercise then gets
  watch = [[seconds, rest after, peak HR, HR drop]] per working set.
- other_sports: the remaining watch recordings (swim, padel, climbing, gym cardio, boxing) with average HR, plus
  days logged in an app (config.json → sports.day_logs) without a watch recording (source = the app's name, e.g. "habitify"; no minutes or HR).
- attempts (climbing recordings): HR on a 1 s grid, running median ± ATTEMPT_SMOOTH s; an attempt = a rise of ATTEMPT_RISE
  bpm from the last low, its peak taken once HR falls ATTEMPT_DROP from it; peaks within ATTEMPT_SEP s merge. Gives count,
  per hour, median peak HR, max HR and median time between peaks.
- easy_share: share of moving HR time at or below LT1, leaving out strides: bursts of
  10-60 s at >= 1.25 x the run's median speed that lift HR by >= 6 bpm within 60 s (GPS
  spikes don't), plus the 90 s after each (HR lags). If the bursts themselves add up to
  more than 10 % of moving time it's not an easy run with strides, so nothing is left
  out. strides_s = seconds left out.
- coros: the watch's own Training Load / Aerobic TE / Anaerobic TE / Focus, matched
  by start time from data/snapshots/coros_te_*.json (2026 only), kept for comparison.
"""

import csv
import gzip
import math
import json
import os
import re
import statistics as st
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import fit_lite
from streams import climb
from strava_export import ExportFiles
import struct

import snapshots
from config import (ROOT, REF_HR, REF_BAND, V150_NEED_MIN, TRIMP_A, TRIMP_B, CACHE_DIR, EXPORT_DIR, require_export, DAY_STARTS_H, MODULES, EASY_SHARE, HR_MAX, HR_REST, LOCAL_TZ, LT1, LTHR, REF_PACES, REP_TRACE_FROM,  # ../config.json
                    RUN_NAME_RULES, SPORTS, THRESHOLD_SPEED, ZONES)
from config import ZONES_COMPARE as STRAVA_ZONES

DATA = ROOT / "data"


def training_day(ls: datetime) -> str:
    """The day a local start time belongs to: before DAY_STARTS_H it is still the previous day, like sleep's wake-up dating."""
    return (ls - timedelta(hours=DAY_STARTS_H)).date().isoformat()

# Z1..Z5 in bpm. ZONES = the athlete's zones; STRAVA_ZONES = an optional second set kept for comparison
# (config.json → hr.zones_compare). See README § Zones.
BEST_EFFORTS = {"1k": 1000, "5k": 5000, "10k": 10000, "hm": 21097.5, "m": 42195}
STEP = 5

# Load model. HR_REST/HR_MAX anchor the TRIMP heart-rate reserve; LT1/LTHR split the
# buckets (same values as ZONES and build.py). Speeds are relative to the threshold pace
# (config.json → threshold_pace_s_per_km): ANAEROBIC_SPEED 3 % faster, DRIFT_SPEED 10 % slower.
ANAEROBIC_SPEED = 1.03 * THRESHOLD_SPEED
DRIFT_SPEED = 0.90 * THRESHOLD_SPEED

LEG_MUSCLES = {"quadriceps", "hamstrings", "glutes", "calves", "abductors", "adductors"}
LEG_SHARE = 0.5  # share of a session's working sets on leg exercises for it to count as a leg session
LEG_MIN_SETS = 6  # or, when the title names legs ("Legs B + Back"), this many leg sets whatever the share: a light leg day is about 6 (8 until 2026-12-24)

RACE_NAME, LONG_NAME, EASY_NAME, INTERVAL_NAME, TEMPO_NAME = (RUN_NAME_RULES[k] for k in ("race", "long", "easy", "intervals", "tempo"))


def env_path(name: str) -> Path:
    """STRAVA_EXPORT_DIR / SPORTS_CACHE_DIR, or their defaults in the project folder (config.py)."""
    if name == "STRAVA_EXPORT_DIR":
        require_export()
        return EXPORT_DIR
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR


def pace_to_speed(p: str) -> float:
    m, s = p.split(":")
    return 1000 / (int(m) * 60 + int(s))


# ── Strength (Hevy) ──────────────────────────────────────────────────────────

# Movement pattern from the exercise name, first match wins (order matters: "Leg Curl" before "Curl", "Upright Row" before
# "Row"). Region groups the patterns for a session's focus and the push/pull and knee/hip balance on strength.html.
PATTERNS = [
    ("plyo", r"hop|jump|bound|pogo|skip"),
    ("calf", r"calf"),
    ("single_leg", r"split squat|lunge|step.?up|single.?leg|pistol|skater"),
    ("leg_iso", r"leg extension|leg curl|nordic|hip ab|hip ad|copenhagen"),
    ("hinge", r"deadlift|hip thrust|glute bridge|back extension|good morning|swing"),
    ("squat", r"squat|leg press"),
    ("v_push", r"overhead press|shoulder press|military|arnold|handstand push|pike push"),
    ("h_push", r"bench|push.?up|chest fly|chest press|dip"),
    ("h_pull", r"(?<!upright )row|face pull|reverse fly|rear delt"),
    ("v_pull", r"pull.?up|chin.?up|pulldown|pull.?over"),
    ("core", r"crunch|plank|leg raise|ab wheel|twist|windmill|pallof|dead bug|hollow|carry|halo|wiper"),
    ("delts", r"raise|upright row"),
    ("biceps", r"curl"),
    ("triceps", r"tricep|pushdown|skull|extension"),
    ("cardio", r"bike|row(ing|er)|run|ski"),
]
PATTERNS = [(k, re.compile(rx, re.I)) for k, rx in PATTERNS]
REGION = {"plyo": "legs", "calf": "legs", "single_leg": "legs", "leg_iso": "legs", "hinge": "legs", "squat": "legs",
          "v_push": "push", "h_push": "push", "delts": "push", "triceps": "push",
          "h_pull": "pull", "v_pull": "pull", "biceps": "pull", "core": "core", "cardio": "cardio", "other": "other"}
FOCUS_SHARE = 0.5  # by sets, a session's focus is the region with at least this share of its working sets, else "mixed"
# Focus from the routine name first (agreed 2026-11-13): a title naming exactly one area decides ("Chest Day" → push);
# "Abs" only counts when nothing else is named ("Chest Day + Abs" is a chest day). Two or more areas ("Chest+Legs",
# "Push+Legs quickie", "Push + Pull ups") → mixed (the athlete's call, 2026-11-13), unless one region has ≥ FOCUS_OVERRIDE
# of the sets: then that region (a chest day with a few pull-ups at the end is push). No area
# ("Morning workout", "Mix Day") → by sets.
FOCUS_BY_NAME = [("push", re.compile(r"\bchest\b|\bpush\b", re.I)), ("pull", re.compile(r"\bback\b|\bpull\b", re.I)),
                 ("legs", re.compile(r"\blegs?\b", re.I)), ("shoulders", re.compile(r"\bshoulders?\b", re.I)),
                 ("core", re.compile(r"\babs\b", re.I))]
FOCUS_OVERRIDE = 0.8  # a two-area name is still decided by the sets when one region has ≥ this share ("Chest day + pull ups": 19 of 22 push)
FOCUS_ACCESSORY = ("core", "cardio")  # left out of the share by sets unless core is the main thing
# Hevy titles carry the gym and a version: "🏋️ 1. Chest Day (MyGym) 2", "Leg Day @ Sports Centre" → "Chest Day", "Leg Day"
ROUTINE_NOISE = re.compile(r"\(.*?\)|@.*$|\b\d+\.\s*|\s\d+$|[^\w\s&+·-]", re.U)
# Which sport a non-run watch recording is (config.json → sports): Strava export activity types and COROS sport codes,
# a sport refined by the activity's name (first match wins), and COROS custom modes, which say nothing about the sport, so
# the athlete's title for the mode decides (unmatched ones are left out).
# Strava export types default to the common ones; COROS codes only come from config.json
STRAVA_DEFAULT = {"Weight Training": "strength", "Workout": "workout", "Rock Climb": "climbing", "Swim": "swim", "Padel": "padel",
                  "Ride": "cycling", "Virtual Ride": "cycling", "Hike": "hike", "Walk": "walk", "Yoga": "yoga", "Tennis": "tennis"}
WATCH_SPORTS = {**SPORTS.get("strava", STRAVA_DEFAULT), **{int(k): v for k, v in SPORTS.get("coros", {}).items()}}
SPORT_BY_NAME = [(sp, re.compile(rx, re.I), to) for sp, rx, to in SPORTS.get("by_name", [])]
CUSTOM_SPORTS = SPORTS.get("custom_codes", [])
CUSTOM_BY_NAME = [(re.compile(rx, re.I), to) for rx, to in SPORTS.get("custom_by_name", [])]


def watch_sport(code, name):
    """WATCH_SPORTS[code], or for a COROS custom mode the sport its name matches (CUSTOM_BY_NAME); None if neither."""
    if code in CUSTOM_SPORTS:
        return next((to for rx, to in CUSTOM_BY_NAME if rx.search(name or "")), None)
    return WATCH_SPORTS.get(code)


def pattern_of(name: str, muscle) -> str:
    for k, rx in PATTERNS:
        if rx.search(name):
            return k
    return {"abdominals": "core", "calves": "calf", "chest": "h_push", "lats": "v_pull", "upper_back": "h_pull"}.get(muscle, "other")


def routine_name(title: str) -> str:
    t = re.sub(r"\s+", " ", ROUTINE_NOISE.sub(" ", title)).strip(" -·")
    return t or title.strip()


def focus_by_name(title: str):
    """The area the routine's name gives: one area → it, two or more → "mixed", none → None (decide by sets)."""
    hits = [k for k, rx in FOCUS_BY_NAME if rx.search(routine_name(title))]
    if len(hits) > 1 and "core" in hits:
        hits.remove("core")
    return hits[0] if len(hits) == 1 else "mixed" if hits else None


def is_leg_session(title: str, n_sets: int, n_leg: int) -> bool:
    """≥ LEG_SHARE of the working sets on legs, or a title that names legs and ≥ LEG_MIN_SETS leg sets (Leg B done inside a longer workout)."""
    named = dict(FOCUS_BY_NAME)["legs"].search(routine_name(title))
    return bool(n_sets) and (n_leg / n_sets >= LEG_SHARE or bool(named) and n_leg >= LEG_MIN_SETS)


PART_BY_NAME = re.compile(r"\b(?:(?P<leg>legs?)(?: day)?(?: (?P<v>A ?\+ ?B|A|B))?|chest|push|back|pull|shoulders?|abs)\b", re.I)
PART_SHARE = 0.15  # a mixed workout without areas in its name lists the regions with at least this share of the sets


def mixed_parts(title: str, regions: dict) -> str:
    """What a mixed session was made of: the areas its name gives, in order ("Legs B + Back"), else its regions by sets ("Legs + Push + Pull")."""
    parts = []
    for m in PART_BY_NAME.finditer(routine_name(title)):
        v = (m["v"] or "").replace(" ", "").upper()
        lab = (f"Legs {v}" if v else "Legs") if m["leg"] else m[0].capitalize()
        if lab not in parts:
            parts.append(lab)
    if len(parts) < 2:
        cls = {k: n for k, n in regions.items() if k not in ("other", "cardio")}
        parts = [k.capitalize() for k, n in sorted(cls.items(), key=lambda t: -t[1]) if n / sum(cls.values()) >= PART_SHARE]
    return " + ".join(parts)


def session_focus(title: str, regions: dict, n_shoulder: int):
    """(focus, share). regions = working sets per region, n_shoulder = classified sets with Hevy primary muscle shoulders.
    By name when the title names one area (two or more: mixed, unless one region has ≥ FOCUS_OVERRIDE of the sets);
    else by sets: core when core is ≥ FOCUS_SHARE of the classified sets; otherwise
    core and cardio are left out and the focus is shoulders (≥ FOCUS_SHARE shoulder sets), else the region with
    ≥ FOCUS_SHARE (a tie stays mixed), else mixed. share = the focus area's share of the sets it was judged on (None when
    mixed), the same way for named sessions, so a named day that was mostly something else shows."""
    cls = {k: v for k, v in regions.items() if k != "other" and v}
    n_all = sum(cls.values())
    main = {k: v for k, v in cls.items() if k not in FOCUS_ACCESSORY}
    n = sum(main.values())

    def share(f):
        if f == "core":
            return cls.get("core", 0) / n_all if n_all else None
        if f == "shoulders":
            return n_shoulder / n if n else None
        return main.get(f, 0) / n if n else None

    named = focus_by_name(title)
    if named == "mixed":
        if n:
            top = max(main, key=main.get)
            if main[top] / n >= FOCUS_OVERRIDE:
                return top, share(top)
        return "mixed", None
    if named:
        return named, share(named)
    if n_all and cls.get("core", 0) / n_all >= FOCUS_SHARE:
        return "core", share("core")
    if not n:
        return "mixed", None
    if n_shoulder / n >= FOCUS_SHARE:
        return "shoulders", share("shoulders")
    top = max(main.values())
    leaders = [k for k, v in main.items() if v == top]
    if len(leaders) == 1 and top / n >= FOCUS_SHARE:
        return leaders[0], share(leaders[0])
    return "mixed", None


STRAVA_MATCH_S = 180  # a COROS record and its Strava copy start within this many seconds of each other


def strava_other(t_local: datetime):
    """The Strava copy of a non-run COROS record after the export (data/snapshots/strava_other_*.json: names and ids of climbing,
    padel, swim, workout, weight training and football): {id, name, sport_type, start_local} starting nearest to t_local
    (naive local time), within STRAVA_MATCH_S, else None."""
    global _STRAVA_OTHER
    if "_STRAVA_OTHER" not in globals():
        by_id = {}
        for snap in sorted((DATA / "snapshots").glob("strava_other_*.json")):
            for x in json.loads(snap.read_text())["activities"]:
                by_id[x["id"]] = x
        _STRAVA_OTHER = [(datetime.fromisoformat(x["start_local"][:19]), x) for x in by_id.values()]
    best = min(_STRAVA_OTHER, key=lambda p: abs((p[0] - t_local).total_seconds()), default=None)
    return best[1] if best and abs((best[0] - t_local).total_seconds()) <= STRAVA_MATCH_S else None


def watch_sessions(export_dir: Path) -> list[dict]:
    """Non-run, non-football watch recordings with average HR: Strava export (to its date) + COROS snapshots (after it).
    {source, id, strava_id (None when unknown), sport, start, end (aware datetimes), avg_hr, name}. Used to put HR on Hevy workouts and list other sports."""
    out = []
    with open(export_dir / "activities.csv", newline="") as fh:
        for r in csv.DictReader(fh):
            sport = WATCH_SPORTS.get(r["Activity Type"])
            if not sport:
                continue
            start = datetime.strptime(r["Activity Date"], "%b %d, %Y, %I:%M:%S %p").replace(tzinfo=timezone.utc)
            out.append({"source": "strava", "id": r["Activity ID"], "strava_id": r["Activity ID"], "sport": sport, "start": start,
                        "end": start + timedelta(seconds=f(r["Elapsed Time"]) or 0), "avg_hr": f(r["Average Heart Rate"]),
                        "name": r["Activity Name"], "file": r["Filename"]})
    last = max((a["start"] for a in out), default=datetime(1970, 1, 1, tzinfo=timezone.utc))
    coros = {}
    for snap in sorted((DATA / "snapshots").glob("coros_other_*.json")):
        for a in json.loads(snap.read_text())["activities"]:
            coros[a["label_id"]] = a
    for a in coros.values():
        start = datetime.fromtimestamp(a["start_ts"], timezone.utc)
        sport = watch_sport(a["sport"], a.get("name"))
        if start <= last + timedelta(hours=1) or not sport:
            continue  # the export already has it (COROS syncs to Strava)
        sv = strava_other(start.astimezone(LOCAL_TZ).replace(tzinfo=None)) or {}
        out.append({"source": "coros", "id": a["label_id"], "strava_id": sv.get("id"), "sport": sport, "start": start,
                    "end": datetime.fromtimestamp(a["end_ts"], timezone.utc), "avg_hr": a.get("avg_hr"),
                    "name": sv.get("name") or a.get("name")})
    for a in out:
        a["sport"] = next((to for sp, rx, to in SPORT_BY_NAME if a["sport"] == sp and rx.search(a["name"] or "")), a["sport"])
    return sorted(out, key=lambda a: a["start"])


ATTEMPT_RISE = 15   # bpm: HR rising this much from the last low marks a climbing attempt (bouldering: 20-60 s on the wall)
ATTEMPT_DROP = 8    # bpm: the attempt's peak counts once HR has fallen this much from it
ATTEMPT_SEP = 45    # s: peaks closer than this to the previous attempt are the same attempt
ATTEMPT_SMOOTH = 5  # s: HR is a running median over ± this many seconds first
ATTEMPT_START = 3   # bpm: an attempt's shaded span on the chart starts where HR last sat within this of the low (to the peak)


def climb_attempts(data: bytes):
    """Attempts in a climbing recording from its HR: each rise of ATTEMPT_RISE bpm from the last low, peaking before HR falls
    ATTEMPT_DROP from it. {attempts, per_hour, peak (median peak HR), max, rest (median s between peaks), hr10 (smoothed HR every
    10 s, None in pauses), spans ([rise start, peak] s per attempt)} or None."""
    rec = [(t, h) for t, _, h, *_ in fit_lite.read_records(data) if h]
    if len(rec) < 300:
        return None
    t0, by_s = rec[0][0], {}
    for t, h in rec:
        by_s[t - t0] = h
    raw, last = [], None
    for i in range(max(by_s) + 1):  # 1 s grid, holding the last value over gaps
        last = by_s.get(i, last)
        raw.append(last)
    hr = [st.median(raw[max(0, i - ATTEMPT_SMOOTH):i + ATTEMPT_SMOOTH + 1]) for i in range(len(raw))]
    peaks, low, cand, rise = [], hr[0], None, 0
    for i, h in enumerate(hr):
        if cand is None:
            low = min(low, h)
            if h - low >= ATTEMPT_RISE:
                cand, rise = (i, h), i
                while rise > 0 and hr[rise - 1] > low + ATTEMPT_START:  # back to where the rise left the low
                    rise -= 1
        elif h > cand[1]:
            cand = (i, h)
        elif cand[1] - h >= ATTEMPT_DROP:
            if not peaks or cand[0] - peaks[-1][0] >= ATTEMPT_SEP:
                peaks.append((*cand, rise))
            cand, low = None, h
    if not peaks:
        return None
    gaps = [b[0] - a[0] for a, b in zip(peaks, peaks[1:])]
    seen = set(by_s)  # 10 s HR trace for the session chart: None where the watch recorded nothing for 10+ s (paused)
    hr10 = [round(hr[i]) if any(j in seen for j in range(i - 5, i + 6)) else None for i in range(0, len(hr), 10)]
    return {"attempts": len(peaks), "per_hour": round(len(peaks) / (len(hr) / 3600), 1), "peak": round(st.median(p[1] for p in peaks)),
            "max": round(max(hr)), "rest": round(st.median(gaps)) if gaps else None,
            "hr10": hr10, "spans": [[r, i] for i, _, r in peaks]}


def add_attempts(others: list[dict], watch: list[dict], export_dir: Path, cache: Path):
    """Climbing recordings get `attempts` (climb_attempts): Strava export FIT from activities.zip, COROS FIT from
    $SPORTS_CACHE_DIR/fit_climb/<labelId>.fit (downloaded at refresh with its real sport: 400, or a custom mode such as 9904)."""
    files = {a["id"]: a.get("file") for a in watch}
    with ExportFiles(export_dir) as zf:
        for a in others:
            if a["sport"] != "climbing" or a["source"] == DAY_LOG_ID:
                continue
            data = None
            if a["source"] == "strava" and files.get(a["id"]):
                raw = zf.read(files[a["id"]])
                data = gzip.decompress(raw) if files[a["id"]].endswith(".gz") else raw
            elif a["source"] == "coros" and (cache / "fit_climb" / f"{a['id']}.fit").exists():
                data = (cache / "fit_climb" / f"{a['id']}.fit").read_bytes()
            a["attempts"] = climb_attempts(data) if data else None


DAY_LOG_SPORTS = SPORTS.get("day_logs", {}).get("sports", [])  # data/snapshots/<sport>_*.json: {days: [dates]} from an app
DAY_LOG_ID = SPORTS.get("day_logs", {}).get("source", "log").lower()  # their `source` in other_sports: the app, e.g. "habitify"


def add_logged_days(others: list[dict]) -> list[dict]:
    """Session days logged in an app (config.json → sports.day_logs; latest data/snapshots/<sport>_*.json per sport) with no
    watch recording of that sport that day → other_sports entries without minutes or HR (source = the app, DAY_LOG_ID). The log is the full
    list; the watch adds HR and time."""
    extra = []
    for sport in DAY_LOG_SPORTS:
        snaps = sorted((DATA / "snapshots").glob(f"{sport}_*.json"))
        if not snaps:
            continue
        watched = {a["date"] for a in others if a["sport"] == sport}
        extra += [{"date": d, "start_local": d + "T00:00", "sport": sport, "minutes": None, "avg_hr": None, "name": None,
                   "source": DAY_LOG_ID, "id": None} for d in json.loads(snaps[-1].read_text())["days"] if d not in watched]
    return sorted(others + extra, key=lambda a: a["start_local"])


def overlap(a0, a1, b0, b1) -> float:
    """Overlap of two time spans as a share of the shorter one."""
    o = (min(a1, b1) - max(a0, b0)).total_seconds()
    return o / max(min((a1 - a0).total_seconds(), (b1 - b0).total_seconds()), 60) if o > 0 else 0.0


SET_HR_LAG = 20  # s after a set's end still counted for its peak HR (HR keeps rising for a few seconds after the effort)
HRR_S = 60       # HR drop this many seconds after a set ends, if the rest lasts that long


def set_match(w, h) -> float:
    """How alike a watch set and a Hevy set look: reps and weight (the watch's own, as typed or counted on it)."""
    sc = 2 if w["reps"] == h["reps"] else 1 if w["reps"] and h["reps"] and abs(w["reps"] - h["reps"]) <= 1 else 0
    sc += 2 if abs((w["kg"] or 0) - (h["kg"] or 0)) < 0.3 else 0
    return sc


def align_sets(ws, hv):
    """Global alignment (Needleman-Wunsch) of watch sets and Hevy sets on set_match; gaps = a set on one side only.
    Returns [(i_watch or None, j_hevy or None)] in order."""
    GAP = -1.5
    n, m = len(ws), len(hv)
    S = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        S[i][0] = i * GAP
    for j in range(1, m + 1):
        S[0][j] = j * GAP
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            S[i][j] = max(S[i - 1][j - 1] + set_match(ws[i - 1], hv[j - 1]) - 2, S[i - 1][j] + GAP, S[i][j - 1] + GAP)
    out, i, j = [], n, m
    while i or j:
        if i and j and S[i][j] == S[i - 1][j - 1] + set_match(ws[i - 1], hv[j - 1]) - 2:
            out.append((i - 1, j - 1)); i -= 1; j -= 1
        elif i and S[i][j] == S[i - 1][j] + GAP:
            out.append((i - 1, None)); i -= 1
        else:
            out.append((None, j - 1)); j -= 1
    return out[::-1]


SPIKE_MIN = 20  # bpm: an HR rise inside a watch "rest" at least this big is taken as a set not pressed on the watch
_FIXES = json.loads((DATA / "fixes.json").read_text()) if (DATA / "fixes.json").exists() else {}
WATCH_FOLD = {k: v["pairs"] for k, v in _FIXES.get("watch_fold", {}).items()}  # COROS record → set pairs that are one set (per side)
REP_HRR_SKIP = _FIXES.get("rep_hrr_skip", {})  # sessions whose recoveries can't be read; {strava_id: why}
# one-off: watch sets (indexes among the active ones) pressed once per side that are one Hevy set each; {labelId: [(a, b)]}


def watch_detail(fit: Path, hv: list[dict]):
    """Per-set timing and HR from a COROS strength FIT (set messages + HR records), and the session's load.
    hv: the Hevy sets in order ({kg, reps, warm, ex}). Pairing: in order when the counts match (working sets, or all
    sets incl. warm-ups); otherwise align_sets on reps and weight. A Hevy set with no watch set gets its timing from an
    HR spike in the rest where it should be (inferred); a watch set with no Hevy set is listed in `extra` (probably
    missing in Hevy). Returns per_hevy (one entry per hv item: [s, rest after, peak HR, HR drop, inferred] or None)."""
    raw = fit.read_bytes()
    rows, sets = fit_lite.read_records(raw), fit_lite.read_sets(raw)
    hr_pts = [(r[0], r[2]) for r in rows if r[2]]
    if not hr_pts:
        return None
    t0 = hr_pts[0][0]
    ts = [t - t0 for t, _ in hr_pts]
    g = list(range(0, int(ts[-1]) + 1, STEP))
    hr = interp(ts, [h for _, h in hr_pts], g)
    gap = gaps(ts, len(g))
    split = trimp_split(hr, gap)

    def hr_at(t):
        i = int((t - t0) // STEP)
        return hr[i] if 0 <= i < len(hr) else None

    def peak_in(a_, b_):
        pk = [h for h in (hr_at(t) for t in range(int(a_), int(b_), STEP)) if h]
        return max(pk) if pk else None
    act = [x for x in sets if x["active"]]
    for a_, b_ in reversed(WATCH_FOLD.get(fit.stem, [])):
        act[a_] = {**act[a_], "end": act[b_]["end"], "duration": act[a_]["duration"] + act[b_]["duration"]}
        del act[b_]
    work =[j for j, h in enumerate(hv) if not h["warm"]]
    if len(act) == len(work):
        pairs, mode = list(zip(range(len(act)), work)), "order"
    elif len(act) == len(hv):
        pairs, mode = list(zip(range(len(act)), range(len(hv)))), "order"
    else:
        pairs = align_sets(act, hv)
        good = sum(1 for i, j in pairs if i is not None and j is not None and set_match(act[i], hv[j]) >= 3)
        mode = "matched" if good >= 0.6 * min(len(act), len(work)) else None
    per = [None] * len(hv)
    extra, spans, n_inf = [], [[round(x["start"] - t0), round(x["end"] - t0)] for x in act], 0
    span_names = [None] * len(act)
    if mode:
        pos = {j: i for i, j in pairs if i is not None and j is not None}
        # timeline of the Hevy sets: watch times where paired, HR spikes in the gaps where not
        times = {}
        for j, i in pos.items():
            times[j] = (act[i]["start"], act[i]["end"], False)
        missing = [j for i, j in pairs if i is None and j is not None and not hv[j]["warm"]]
        for j in missing:
            prev_end = max((times[k][1] for k in times if k < j), default=hr_pts[0][0])
            next_start = min((times[k][0] for k in times if k > j), default=hr_pts[-1][0])
            lo, hi = int(prev_end) + 30, int(next_start) - 10
            vals = [(t, hr_at(t)) for t in range(lo, hi, STEP) if hr_at(t)]
            if not vals:
                continue
            tp, pk = max(vals, key=lambda v: v[1])
            base = min(v for t, v in vals if t <= tp)
            if pk - base >= SPIKE_MIN:
                dur_ = st.median(x["duration"] for x in act)
                times[j] = (tp - SET_HR_LAG / 2 - dur_, tp - SET_HR_LAG / 2, True)
                spans.append([round(times[j][0] - t0), round(times[j][1] - t0)])
                span_names.append(hv[j]["ex"])
                n_inf += 1
        for i, j in pairs:
            if i is not None and j is not None:
                span_names[i] = hv[j]["ex"]
        order = sorted(times)
        for k, j in enumerate(order):
            a_, b_, inf = times[j]
            nxt = times[order[k + 1]][0] if k + 1 < len(order) else None
            rest = nxt - b_ if nxt else None
            pk = peak_in(a_, b_ + SET_HR_LAG)
            after = hr_at(b_ + SET_HR_LAG + HRR_S) if rest and rest >= SET_HR_LAG + HRR_S else None
            per[j] = [round(b_ - a_), round(rest) if rest is not None else None, round(pk) if pk else None,
                      round(pk - after) if pk and after else None, inf]
        for i, j in pairs:
            if i is not None and j is None:
                before = next((hv[jj]["ex"] for ii, jj in reversed(pairs[:pairs.index((i, j))]) if jj is not None), hv[0]["ex"] if hv else "")
                extra.append({"after": before, "kg": act[i]["kg"], "reps": act[i]["reps"], "t": round(act[i]["start"] - t0)})
    rests = [x[1] for x in per if x and x[1] is not None]
    return {"per_hevy": per, "aligned": mode, "n_sets": len(act), "inferred": n_inf, "extra": extra,
            "work_s": round(sum(x["duration"] for x in act)), "rest_median": round(st.median(rests)) if rests else None,
            "hr_max": max(h for _, h in hr_pts), "load": round(sum(split), 1), "load_split": [round(x, 1) for x in split],
            # for the session chart on strength.html: HR every 10 s from the first HR point, sets as [start, end] in s from it
            "hr10": [round(h) if h else None for h in hr[::2]],
            "spans": [sp + [nm or "", i >= len(act)] for i, (sp, nm) in sorted(enumerate(zip(spans, span_names)), key=lambda t: t[1][0][0])]}

def strength_sessions(cache: Path, watch: list[dict]):
    """Every gym session of the strength connectors (strength_log.py: Hevy, a Strong or Hevy CSV export…), oldest first,
    with every exercise (pattern, muscle, working sets) and the watch's HR when a strength recording overlaps it (≥ 50 %
    of the shorter span, or starts within 20 min). Returns (sessions, other sports)."""
    import strength_log
    log = strength_log.sessions()
    if not log:
        return [], watch_others(watch, set())
    used = set()
    out = []
    for w in log:
        start, end = w["start_dt"], w["end_dt"]
        n_sets = n_leg = 0
        legs, exercises, kept = [], [], []
        regions = {}
        for e in w["exercises"]:
            sets = [s for s in e["sets"] if s.get("kind") != "warmup" and (s.get("reps") or s.get("seconds"))]
            if not sets:
                continue
            kept.append(e)
            muscle = e.get("muscle")
            pat = pattern_of(e["name"], muscle)
            n_sets += len(sets)
            regions[REGION[pat]] = regions.get(REGION[pat], 0) + len(sets)
            rows = [[s.get("kg"), s.get("reps"), s.get("seconds")] for s in sets]
            exercises.append({"name": e["name"], "muscle": muscle, "secondary": e.get("secondary") or [],
                              "type": e.get("type"), "pattern": pat,
                              "sets": [r + [s.get("rpe")] for r, s in zip(rows, sets)]})
            if muscle in LEG_MUSCLES:
                n_leg += len(sets)
                legs.append({"name": e["name"], "muscle": muscle, "sets": rows})
        # focus ignores unclassified sets (region "other": handstand holds, rotator-cuff work); a shoulder day is mostly
        # delts by Hevy's primary muscle (press, raises, rear-delt flyes), which the push/pull regions split in two
        n_sh = sum(len(x["sets"]) for x in exercises
                   if x["muscle"] == "shoulders" and REGION[x["pattern"]] not in ("other",) + FOCUS_ACCESSORY)
        focus, focus_share = session_focus(w["title"], regions, n_sh)
        hr = None
        for a in watch:
            if a["sport"] != "strength" or a["id"] in used or not a["avg_hr"]:
                continue
            if overlap(start, end, a["start"], a["end"]) >= 0.5 or abs((a["start"] - start).total_seconds()) <= 1200:
                used.add(a["id"])
                hr = {"avg": round(a["avg_hr"]), "minutes": round((a["end"] - a["start"]).total_seconds() / 60), "source": a["source"], "id": a["id"], "strava_id": a.get("strava_id")}
                break
        detail = None
        if hr and hr["source"] == "coros" and (cache / "fit_strength" / f"{hr['id']}.fit").exists():
            hv, owner = [], []
            for e, src in zip(exercises, kept):
                for s_ in src["sets"]:
                    if s_.get("reps") or s_.get("seconds"):
                        hv.append({"kg": s_.get("kg"), "reps": s_.get("reps"), "warm": s_.get("kind") == "warmup", "ex": e["name"]})
                        owner.append(e)
            detail = watch_detail(cache / "fit_strength" / f"{hr['id']}.fit", hv)
            if detail and detail["aligned"]:
                # each exercise's working sets get their watch entry: [seconds, rest after (s), peak HR, HR drop 60 s into the rest, inferred]
                for e in exercises:
                    e["watch"] = []
                for h, e, x in zip(hv, owner, detail["per_hevy"]):
                    if not h["warm"]:
                        e["watch"].append(x)
        ls = start.astimezone(LOCAL_TZ)
        out.append({"id": w["id"], "app": w["label"], "date": training_day(ls), "start_local": ls.strftime("%Y-%m-%dT%H:%M"),
                    "title": w["title"], "routine": routine_name(w["title"]), "minutes": round((end - start).total_seconds() / 60),
                    "sets": n_sets, "leg_sets": n_leg, "leg": is_leg_session(w["title"], n_sets, n_leg),
                    "focus": focus, "focus_share": None if focus_share is None else round(focus_share, 2), "regions": regions,
                    "parts": mixed_parts(w["title"], regions) if focus == "mixed" else None,
                    "rpe_sets": sum(1 for x in exercises for s in x["sets"] if s[3] is not None),
                    "hr": hr, "watch": {k: v for k, v in detail.items() if k != "per_hevy"} if detail else None,
                    "exercises": exercises, "leg_exercises": legs})
    return sorted(out, key=lambda x: x["start_local"]), watch_others(watch, used)


def watch_others(watch: list[dict], used: set) -> list[dict]:
    """Watch recordings that aren't a Hevy session's (`used`) nor strength: the other sports."""
    return [{"date": training_day(a["start"].astimezone(LOCAL_TZ)), "start_local": a["start"].astimezone(LOCAL_TZ).strftime("%Y-%m-%dT%H:%M"),
               "sport": a["sport"], "minutes": round((a["end"] - a["start"]).total_seconds() / 60),
               "avg_hr": round(a["avg_hr"]) if a["avg_hr"] else None, "name": a["name"], "source": a["source"], "id": a["id"], "strava_id": a.get("strava_id")}
            for a in watch if a["id"] not in used and a["sport"] != "strength"]


# ── Loading ──────────────────────────────────────────────────────────────────

def f(x):
    try:
        return float(x.replace(",", "")) if x not in ("", None) else None
    except ValueError:
        return None


def load_shoes() -> list[dict]:
    """Shoes from the newest gear snapshot of each connector (gear_<connector>_*.json; the older gear_* and strava_gear_*
    were Strava's), together; [] if none. A shoe in two of them: the newer snapshot's."""
    newest = {}
    for snap in snapshots.files("gear"):  # oldest first: a later snapshot of a connector replaces its earlier one
        newest[snapshots.connector_of(snap) or "strava"] = snap
    shoes = {}
    for snap in sorted(newest.values(), key=snapshots.stamp):
        shoes.update({sh["id"]: sh for sh in json.loads(snap.read_text())["shoes"]})
    return list(shoes.values())


SAME_RUN_S = 60  # two sources' runs starting within this many seconds are the same run (as import_files.py)


def _secs(start_local: str) -> float:
    return (datetime.fromisoformat(start_local[:19]) - datetime(2000, 1, 1)).total_seconds()


def load_runs(export_dir: Path) -> list[dict]:
    """Runs from the export CSV, then the runs snapshots (runs_*, or the older strava_runs_*). `shoe` = gear id: the export's
    "Activity Gear" (a name, matched to the shoe list), then a snapshot run's gear_id, and the gear snapshots' run maps
    (backfill and re-tags) by date.

    Several sources can bring the same run (the history and a connector, or two connectors): a run belongs to the first
    that brought it (the history, then the snapshots by date), and keeps its id and name. Another source's copy, starting
    within SAME_RUN_S of it, only fills what it lacks (heart rate, elevation, a shoe), and its id goes into `alt_ids`, so
    its file can stand in when the owner has none. A later snapshot of the owner's own id overrides as before."""
    shoes = load_shoes()
    by_name = {f'{s.get("brand", "")} {s.get("model", "")} {s["name"]}': s["id"] for s in shoes}
    # shoes from a source without brand and model (intervals.icu): the archive's "Brand Model Name" ends with the name
    by_tail = sorted(((s["name"].strip().lower(), s["id"]) for s in shoes if not s.get("brand") and s["name"].strip()), key=lambda x: -len(x[0]))
    def shoe_of(gear: str):
        return by_name.get(gear) or next((i for n, i in by_tail if gear.lower().endswith(n)), None)
    runs = {}
    with open(export_dir / "activities.csv", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["Activity Type"] != "Run":
                continue
            gear = r.get("Activity Gear") or ""
            if gear and by_name and not shoe_of(gear):  # no gear snapshot at all: shoes are simply off
                print(f"warning: export shoe {gear!r} (run {r['Activity ID']}) not in the gear snapshot")
            start = datetime.strptime(r["Activity Date"], "%b %d, %Y, %I:%M:%S %p").replace(tzinfo=timezone.utc)
            runs[r["Activity ID"]] = {
                "id": r["Activity ID"],
                "start_local": start.astimezone(LOCAL_TZ).strftime("%Y-%m-%dT%H:%M:%S"),
                "name": r["Activity Name"],
                "distance": f(r["Distance"]),
                "moving_time": f(r["Moving Time"]),
                "elapsed_time": f(r["Elapsed Time"]),
                "elevation_gain": f(r["Elevation Gain"]),
                "avg_hr": f(r["Average Heart Rate"]),
                "max_hr": f(r["Max Heart Rate"]),
                "gap_speed": f(r["Average Grade Adjusted Pace"]),
                "relative_effort": f(r["Relative Effort"]),
                "tags": [],
                "shoe": shoe_of(gear) if gear else None,
            }
    owner = {}  # another source's run id → the id of the run it was merged into
    by_minute = {}  # start minute → run ids, to find the same run from another source
    def index(rid):
        by_minute.setdefault(int(_secs(runs[rid]["start_local"]) // 60), []).append(rid)
    for rid in runs:
        index(rid)
    for snap in snapshots.files("runs"):
        for r in json.loads(snap.read_text())["runs"]:
            new = {k: v for k, v in r.items() if k not in ("coros_label_id", "gear_id")}
            rid = owner.get(r["id"], r["id"])
            if rid not in runs:
                t = _secs(r["start_local"])
                rid = next((i for m in (int(t // 60) - 1, int(t // 60), int(t // 60) + 1) for i in by_minute.get(m, [])
                            if abs(_secs(runs[i]["start_local"]) - t) <= SAME_RUN_S), r["id"])
            if rid == r["id"]:  # the run's own source: it overrides (renames, re-tags)
                base = runs.get(rid)
                new["shoe"] = r["gear_id"] if "gear_id" in r else (base or {}).get("shoe")
                runs[rid] = {**(base or {}), **new}
                if base is None:
                    index(rid)
                continue
            owner[r["id"]] = rid  # another source's copy: fills only what the owner lacks
            run = runs[rid]
            for k, v in new.items():
                if k not in ("id", "name", "start_local") and v not in (None, [], "") and run.get(k) in (None, [], ""):
                    run[k] = v
            if not run.get("shoe") and r.get("gear_id"):
                run["shoe"] = r["gear_id"]
            if r["id"] not in run.setdefault("alt_ids", []):
                run["alt_ids"].append(r["id"])
    # the gear snapshots' run maps win over older runs snapshots (date order: a later re-pull of a run wins over them again)
    stamp = snapshots.stamp
    for snap in snapshots.files("gear"):
        newer = {r["id"] for s in snapshots.files("runs") if stamp(s) > stamp(snap)
                 for r in json.loads(s.read_text())["runs"] if "gear_id" in r}
        for i, g in json.loads(snap.read_text()).get("runs", {}).items():
            if i in runs and i not in newer:
                runs[i]["shoe"] = g
    return sorted(runs.values(), key=lambda r: r["start_local"])


def load_stream(cache: Path, run_id: str):
    p = cache / f"{run_id}.json.gz"
    return json.load(gzip.open(p)) if p.exists() else None


# ── Stream processing ────────────────────────────────────────────────────────

def interp(ts, xs, g):
    """Linear interpolation of xs (with Nones) at sorted times g."""
    pts = [(t, x) for t, x in zip(ts, xs) if x is not None]
    if len(pts) < 2:
        return [None] * len(g)
    out, j = [], 0
    for t in g:
        while j < len(pts) - 2 and pts[j + 1][0] < t:
            j += 1
        (t0, x0), (t1, x1) = pts[j], pts[j + 1]
        if t < t0 - 10 or t > t1 + 10:
            out.append(None)
        elif t1 == t0:
            out.append(x0)
        else:
            out.append(x0 + (x1 - x0) * min(max((t - t0) / (t1 - t0), 0), 1))
    return out


def gaps(ts, n):
    """Grid points inside recording gaps > 20 s (auto-pause / smart recording holes)."""
    gap = [False] * n
    for a, b in zip(ts, ts[1:]):
        if b - a > 20:
            for i in range(int(a // STEP) + 1, min(int(b // STEP) + 1, n)):
                gap[i] = True
    return gap


def grid(stream):
    ts = stream["t"]
    T = ts[-1]
    g = list(range(0, int(T) + 1, STEP))
    d = interp(ts, stream["d"], g) if stream.get("d") else [None] * len(g)
    hr = interp(ts, stream["hr"], g) if stream.get("hr") else [None] * len(g)
    known = [a for a in stream.get("alt") or [] if a is not None]
    # a flat altitude line (some export files hold one constant altitude throughout) is no altitude at all
    alt = interp(ts, stream["alt"], g) if known and max(known) - min(known) >= 1 else [None] * len(g)
    gap = gaps(ts, len(g))

    w = 30 // STEP // 2  # ±15 s
    v = [None] * len(g)
    for i in range(w, len(g) - w):
        if d[i - w] is not None and d[i + w] is not None:
            v[i] = (d[i + w] - d[i - w]) / (2 * w * STEP)
    moving = [vi is not None and vi > 1.2 and not gp for vi, gp in zip(v, gap)]
    return g, d, hr, alt, v, moving


def zone_of(h, zones=ZONES):
    for k, (lo, hi) in enumerate(zones):
        if lo <= h <= hi:
            return k
    return None


def trimp_split(hr, gap, v=None):
    """Banister TRIMP per bucket [low aerobic, high aerobic, anaerobic]."""
    split = [0.0, 0.0, 0.0]
    for i, h in enumerate(hr):
        if h is None or gap[i]:
            continue
        vi = v[i] if v is not None else None
        fast = vi is not None and vi >= ANAEROBIC_SPEED
        slow = vi is not None and vi < DRIFT_SPEED
        x = 1.0 if fast else min(max((h - HR_REST) / (HR_MAX - HR_REST), 0), 1)
        k = 2 if fast or (h >= LTHR and not slow) else 1 if h > LT1 else 0
        split[k] += STEP / 60 * x * TRIMP_A * math.exp(TRIMP_B * x)
    return split


def steady_pairs(g, d, hr, alt, v, moving):
    pairs = []
    win, half = 120 // STEP, 60 // STEP
    for i in range(max(480 // STEP, win), len(g), 15 // STEP):
        if hr[i] is None or not moving[i]:
            continue
        seg = v[i - win + 1:i + 1]
        if not all(moving[i - win + 1:i + 1]) or any(x is None for x in seg):
            continue
        mean = sum(seg) / len(seg)
        if not 1.9 <= mean <= 6.5 or st.pstdev(seg) / mean > 0.06:
            continue
        if alt[i] is not None and alt[i - half] is not None and d[i] - d[i - half] > 0:
            if abs((alt[i] - alt[i - half]) / (d[i] - d[i - half])) > 0.03:
                continue
        vm = sum(v[i - half + 1:i + 1]) / half
        pairs.append((round(vm, 3), round(hr[i], 1)))
    return pairs


LONG_S, LONG_MIN_N, LONG_GRADE = 300, 2, 0.015  # v150_est: section length (s), sections needed, steepest net grade


def long_sections(g, d, hr, alt, ok):
    """(m/s, bpm) of back-to-back LONG_S sections after the 8-min warm-up without a stop or stride. GPS noise that makes
    the pace too uneven for steady_pairs mostly averages out over 5 min; so does real unevenness, hence only an estimate."""
    out, w, i = [], LONG_S // STEP, 480 // STEP
    while i + w < len(g):
        bad = [j for j in range(i, i + w + 1) if not ok[j] or hr[j] is None or d[j] is None]
        if bad:
            i = bad[-1] + 1
            continue
        dist = d[i + w] - d[i]
        flat = alt[i] is None or alt[i + w] is None or dist <= 0 or abs(alt[i + w] - alt[i]) / dist <= LONG_GRADE
        if flat:
            out.append((dist / LONG_S, st.mean(hr[i:i + w + 1])))
        i += w
    return out


def best_efforts(stream):
    ts, ds = stream["t"], stream.get("d")
    if not ds:
        return {}
    pts = [(t, x) for t, x in zip(ts, ds) if x is not None]
    out = {}
    for key, D in BEST_EFFORTS.items():
        if not pts or pts[-1][1] - pts[0][1] < D * 0.995:
            continue
        best, j = None, 0
        for i in range(len(pts)):
            while j < len(pts) and pts[j][1] - pts[i][1] < D:
                j += 1
            if j == len(pts):
                break
            (tj0, dj0), (tj1, dj1) = pts[j - 1], pts[j]
            need = pts[i][1] + D
            tj = tj0 + (tj1 - tj0) * ((need - dj0) / (dj1 - dj0) if dj1 > dj0 else 1)
            dt = tj - pts[i][0]
            if best is None or dt < best:
                best = dt
        if best:
            out[key] = round(best)
    return out


def km_splits(g, d, hr):
    splits, next_km, last_t, hrs = [], 1000, 0, []
    for t, x, h in zip(g, d, hr):
        if x is None:
            continue
        if h is not None:
            hrs.append(h)
        if x >= next_km:
            splits.append([t - last_t, round(st.mean(hrs)) if hrs else None])
            last_t, hrs, next_km = t, [], next_km + 1000
    return splits


def classify(run, overrides):
    if run["id"] in overrides:
        return overrides[run["id"]]["type"]
    name, minutes = run["name"], (run.get("moving_time") or 0) / 60
    if "Race" in run.get("tags", []) or RACE_NAME.match(name):
        return "race"
    if minutes >= 75 or (LONG_NAME.search(name) and minutes >= 60):
        return "long"
    if EASY_NAME.search(name):
        return "easy"
    if INTERVAL_NAME.search(name):
        return "intervals"
    if TEMPO_NAME.search(name):
        return "tempo"
    return "easy"


def stride_mask(v, hr, moving):
    """Grid points inside strides (+ 90 s of HR lag after each), or all False."""
    mv = [x for x, m in zip(v, moving) if m and x is not None]
    n = len(v)
    mask = [False] * n
    if len(mv) < 60:
        return mask
    fast_v = 1.25 * st.median(mv)
    burst_s, lag = 0, 90 // STEP
    i = 0
    while i < n:
        if moving[i] and v[i] is not None and v[i] >= fast_v:
            j = i
            while j + 1 < n and moving[j + 1] and v[j + 1] is not None and v[j + 1] >= fast_v:
                j += 1
            h0 = hr[i]
            after = [h for h in hr[i:i + 60 // STEP + 1] if h is not None]
            # a real stride lifts HR; a GPS spike doesn't
            if 10 <= (j - i + 1) * STEP <= 60 and h0 is not None and after and max(after) - h0 >= 6:
                burst_s += (j - i + 1) * STEP
                for k in range(i, min(j + 1 + lag, n)):
                    mask[k] = True
            i = j + 1
        else:
            i += 1
    return mask if burst_s <= 0.10 * sum(moving) * STEP else [False] * n


def easy_share(hr, moving, mask):
    pts = [h for h, m, x in zip(hr, moving, mask) if m and not x and h is not None]
    if len(pts) * STEP < 300:
        return None
    return round(sum(1 for h in pts if round(h) <= LT1) / len(pts), 3)


def easy_or_steady(share):
    return "steady" if share is not None and share < EASY_SHARE else "easy"


def analyse(run, stream):
    g, d, hr, alt, v, moving = grid(stream)
    out = {}

    has_hr = any(h is not None for h in hr)  # without it zones and load are left out: 0 would read as "no effort"
    for key, table in (("zones", ZONES), ("zones_strava", STRAVA_ZONES)) if has_hr else ():
        zones = [0] * 5
        for h, m in zip(hr, moving):
            if m and h is not None:
                k = zone_of(round(h), table)
                if k is not None:
                    zones[k] += STEP
        out[key] = zones
    moving_hr = [h for h, m in zip(hr, moving) if m and h is not None]
    out["hr_med"] = round(st.median(moving_hr)) if moving_hr else None
    mask = stride_mask(v, hr, moving)
    out["easy_share"] = easy_share(hr, moving, mask)
    out["strides_s"] = sum(mask) * STEP
    if not run.get("avg_hr") and moving_hr:  # MCP-listed runs carry no average HR
        out["avg_hr"] = round(st.mean(moving_hr), 1)

    mv = [x for x, m in zip(v, moving) if m and x is not None]
    # 60 s mean speeds to detect interval sessions
    blocks = [st.mean(mv[i:i + 12]) for i in range(0, len(mv) - 11, 12)]
    out["speed_cv"] = round(st.pstdev(blocks) / st.mean(blocks), 3) if len(blocks) >= 5 else None
    intervals = out["speed_cv"] is not None and out["speed_cv"] > 0.15

    pairs = steady_pairs(g, d, hr, alt, v, moving)
    out["_pairs"] = pairs
    out["_long"] = long_sections(g, d, hr, alt, [m and not k for m, k in zip(moving, mask)])
    out["steady_n"] = len(pairs)
    if pairs:
        out["steady_v"] = round(st.median(p[0] for p in pairs), 3)
        out["steady_hr"] = round(st.median(p[1] for p in pairs), 1)

    # on easy and long runs, drift is measured on the easy running only: strides (+ their HR lag) are left out.
    # Races and workouts keep every point (there the "bursts" are surges and finish kicks, part of the effort).
    skip = mask if run.get("type") in ("easy", "long") else [False] * len(mask)
    # computed from 10 min measured (after the warm-up, without strides); under 30 min (a plain 40-min run) it's
    # flagged rough: halves of a few minutes mix real drift with noise and HR lag
    if not intervals:
        idx = [i for i, m in enumerate(moving) if m and not skip[i] and g[i] >= 600 and hr[i] is not None and v[i] is not None]
        if len(idx) * STEP >= 10 * 60:
            h1, h2 = idx[:len(idx) // 2], idx[len(idx) // 2:]
            ef = lambda ii: st.mean(v[i] for i in ii) / st.mean(hr[i] for i in ii)
            e1, e2 = ef(h1), ef(h2)
            out["decoupling"] = round((e1 - e2) / e1 * 100, 1)
            out["decoupling_min"] = round(len(idx) * STEP / 60)
            out["decoupling_rough"] = len(idx) * STEP < 30 * 60
            # each half's mean speed (m/s) and HR, for the worked examples under Drift in reviews.html → Reading this page
            out["drift_halves"] = [[round(st.mean(v[i] for i in ii), 3), round(st.mean(hr[i] for i in ii), 1)] for ii in (h1, h2)]

    # quality sessions since the plan started: a 15 s trace [s, m, bpm] so build.py can find the reps and score them
    # against the session's prescription (pace range, HR cap): see quality_execution() in build.py
    # races too, for the HR caps in their plans (race_execution in build.py: "HR ≤ 172 on climbs" needs the altitude)
    if run.get("type") in ("tempo", "intervals", "race") and run["start_local"] >= REP_TRACE_FROM:
        out["rep_trace"] = [[g[i], round(d[i]), round(hr[i]) if hr[i] is not None else None,
                             round(alt[i], 1) if alt and alt[i] is not None else None]
                            for i in range(0, len(g), 3) if d[i] is not None]

    if has_hr:
        split = trimp_split(hr, gaps(stream["t"], len(g)), v)
        out["load"] = round(sum(split), 1)
        out["load_split"] = [round(x, 1) for x in split]

    out["best"] = best_efforts(stream)
    if (run.get("distance") or 0) >= 4000:
        out["splits"] = km_splits(g, d, hr)
    out["has_alt"] = any(a is not None for a in alt)
    if out["has_alt"]:
        out.update(climb_vam(g, d, alt, moving))
    return out


CLIMB_SEG, CLIMB_GRADE = 200, 0.04  # climbing = 200 m stretches rising >= 4% (same rule as build.py's race HR caps)


def climb_vam(g, d, alt, moving):
    """From the altitude, over CLIMB_SEG stretches: `climb_vam` = metres gained per hour on the climbing stretches only
    (grade >= CLIMB_GRADE, moving time inside them), `climb_s` / `climb_m` (their time and gain). {} without enough climbing."""
    idx = [i for i in range(len(g)) if d[i] is not None and alt[i] is not None]
    if len(idx) < 10:
        return {}
    up_m = up_s = 0.0
    j, k = idx[0], 1
    for i in idx[1:]:
        if d[i] - d[j] < CLIMB_SEG and i != idx[-1]:
            continue
        seg, rise = d[i] - d[j], alt[i] - alt[j]
        if seg > 0:
            gr = rise / seg
            if gr >= CLIMB_GRADE:
                up_m += rise
                up_s += sum(STEP for x in range(j, i) if moving[x])
        j = i
    if up_s < 120:
        return {}
    return {"climb_vam": round(up_m / (up_s / 3600)), "climb_s": up_s, "climb_m": round(up_m)}


# ── COROS training effect and non-run activities ───────────────────────────

# HR sports in the load balance (config.json → sports.load, by COROS sport code), and when a moment counts as playing
_LOAD = {int(k): v for k, v in SPORTS.get("load", {}).items()}
SPORT_NAMES = {k: v["name"] for k, v in _LOAD.items()}
# Minutes played, per team sport (its play_hr / play_min_s): on court HR stays high (futsal: ~165-195), on the bench it
# falls ~30-50 bpm within a couple of minutes. A recorded point counts as played when the 30 s median HR is >= play_hr;
# bench stretches shorter than play_min_s (default 60) are kept as play (a breather on court) and play stretches shorter
# than that are dropped (warm-up bursts). Works on paused and continuous recordings alike.


def play_spans(on):
    """The play mask as [start, end] seconds (from the recording's start), for the chart on strength.html."""
    out, i = [], 0
    while i < len(on):
        if on[i]:
            j = i
            while j < len(on) and on[j]:
                j += 1
            out.append([i * STEP, j * STEP])
            i = j
        else:
            i += 1
    return out


def played_mask(hr, gap, play_hr, play_min_s=60):
    """Per 5 s grid point: on court or not (see the minutes-played note above)."""
    n, w = len(hr), 30 // STEP // 2
    on = []
    for i in range(n):
        win = [h for j, h in enumerate(hr[max(0, i - w):i + w + 1], max(0, i - w)) if h and not gap[j]]
        on.append(not gap[i] and bool(win) and st.median(win) >= play_hr)
    k = play_min_s // STEP

    def runs(flags):
        i = 0
        while i < n:
            j = i
            while j < n and flags[j] == flags[i]:
                j += 1
            yield i, j, flags[i]
            i = j
    # fill short bench breaks between play, then drop short play bursts; gaps stay off
    for i, j, v in list(runs(on)):
        if not v and j - i < k and 0 < i and j < n and not any(gap[i:j]):
            on[i:j] = [True] * (j - i)
    for i, j, v in list(runs(on)):
        if v and j - i < k:
            on[i:j] = [False] * (j - i)
    return on


def load_coros_te() -> list[dict]:
    """Latest COROS load/TE per labelId, with local start time."""
    acts = {}
    for snap in sorted((DATA / "snapshots").glob("coros_te_*.json")):
        for a in json.loads(snap.read_text())["activities"]:
            a = dict(a, start_local=datetime.fromtimestamp(a["start_ts"], LOCAL_TZ).strftime("%Y-%m-%dT%H:%M:%S"))
            acts[a["label_id"]] = a
    return sorted(acts.values(), key=lambda a: a["start_ts"])


def attach_coros(runs, te):
    """Match COROS activities to runs by start time (±3 min)."""
    for a in te:
        if a["sport"] != 100:
            continue
        t = datetime.fromisoformat(a["start_local"])
        for r in runs:
            if r["start_local"][:10] == a["start_local"][:10] and abs((datetime.fromisoformat(r["start_local"]) - t).total_seconds()) <= 180:
                r["coros"] = {k: a[k] for k in ("load", "aerobic_te", "anaerobic_te", "focus")}
                break


def other_activities(cache: Path, te) -> list[dict]:
    """Non-run activities in the load balance (config.json → sports.load, e.g. football) with streams in streams_other/<labelId>.json.gz."""
    out = []
    for a in te:
        if a["sport"] == 100 or a["sport"] not in SPORT_NAMES:  # runs, and sports not counted as load
            continue
        sv = strava_other(datetime.fromisoformat(a["start_local"][:19])) or {}
        row = {"id": a["label_id"], "strava_id": sv.get("id"), "sport": SPORT_NAMES.get(a["sport"], str(a["sport"])), "start_local": a["start_local"],
               "coros": {k: a[k] for k in ("load", "aerobic_te", "anaerobic_te", "focus")}}
        stream = load_stream(cache, a["label_id"])
        if stream and stream.get("hr"):
            g = list(range(0, int(stream["t"][-1]) + 1, STEP))
            hr = interp(stream["t"], stream["hr"], g)
            gap = gaps(stream["t"], len(g))
            split = trimp_split(hr, gap)
            cfg = _LOAD[a["sport"]]
            on = played_mask(hr, gap, cfg["play_hr"], cfg.get("play_min_s", 60)) if cfg.get("play_hr") else [False] * len(g)  # on court
            row.update(duration=stream["t"][-1], played=sum(on) * STEP, avg_hr=round(st.mean(h for h in stream["hr"] if h), 1),
                       load=round(sum(split), 1), load_split=[round(x, 1) for x in split],
                       # for the match chart on strength.html: HR every 10 s (None in recording gaps), play as [start, end] s
                       hr10=[None if gap[i] or not h else round(h) for i, h in enumerate(hr)][::2], play=play_spans(on))
        out.append(row)
    return out


# ── v150 (needs all runs for the pooled slope) ───────────────────────────────

SLOPE_RUNS, SLOPE_STEADY = 8, 20  # the slope needs a calendar year with this many runs, each with this many 15 s steady points


def slope_runs(runs) -> int:
    """How many runs the slope has to work with: the most in any one calendar year (under SLOPE_RUNS: no slope yet)."""
    years = [r["start_local"][:4] for r in runs if r.get("steady_n", 0) >= SLOPE_STEADY and r["type"] != "race"]
    return max((years.count(y) for y in set(years)), default=0)


def pooled_slope(runs):
    """Slope of HR vs speed (bpm per m/s) across steady non-race runs, demeaned per
    year so fitness changes between years don't leak into it. Within a single run
    speed barely varies and noise flattens the fit (~9 bpm per m/s), hence between-run."""
    by_year = {}
    for r in runs:
        if r.get("steady_n", 0) >= SLOPE_STEADY and r["type"] != "race":
            by_year.setdefault(r["start_local"][:4], []).append((r["steady_v"], r["steady_hr"]))
    num = den = 0.0
    for pts in by_year.values():
        if len(pts) < SLOPE_RUNS:
            continue
        mv = st.mean(p[0] for p in pts)
        mh = st.mean(p[1] for p in pts)
        num += sum((p[0] - mv) * (p[1] - mh) for p in pts)
        den += sum((p[0] - mv) ** 2 for p in pts)
    return num / den if den else None


def hr_at_pace(pairs, slope):
    # ±4.5 % tiles the 30 s steps between reference paces; each pair is moved onto the
    # reference pace along the between-run slope so the wider window doesn't bias it
    hap = {}
    for p in REF_PACES:
        ref = pace_to_speed(p)
        near = [h + slope * (ref - vv) for vv, h in pairs if abs(vv - ref) / ref <= 0.045]
        if len(near) >= 8:  # ≥ 2 min of steady running at that pace
            hap[p] = round(st.median(near), 1)
    return hap


V150_ROUGH_MIN = 10  # minutes of steady running within REF_BAND of REF_HR below which one run's pace at REF_HR is marked ≈


def v150_minutes(pairs):
    return sum(1 for p in pairs if REF_HR - REF_BAND <= p[1] <= REF_HR + REF_BAND) * 15 / 60


def v_at_150(pairs, slope):
    band = [p for p in pairs if REF_HR - REF_BAND <= p[1] <= REF_HR + REF_BAND]
    if v150_minutes(pairs) < V150_NEED_MIN or not slope:
        return None
    v = st.median(p[0] for p in band)
    h = st.median(p[1] for p in band)
    return round(v + (REF_HR - h) / slope, 3)


def v150_estimate(sections, slope):
    """Pace at REF_HR from long_sections, for runs without a v150: median of the sections within REF_BAND, each shifted to REF_HR."""
    near = [v + (REF_HR - h) / slope for v, h in sections if abs(h - REF_HR) <= REF_BAND] if slope else []
    return round(st.median(near), 3) if len(near) >= LONG_MIN_N else None


def v150_pair_paces(pairs, slope):
    """Every steady pair within REF_BAND of REF_HR shifted to REF_HR on its own, as sec/km: for the pooled model in
    v150_compare.py (all steady points of the window in one median, instead of one value per run)."""
    out = []
    for v, h in pairs:
        if REF_HR - REF_BAND <= h <= REF_HR + REF_BAND:
            s = v + (REF_HR - h) / slope
            if s > 1.5:
                out.append(round(1000 / s))
    return out


def watch_laps(path, start):
    """The watch's own laps from the run's COROS FIT (lap button, auto-lap or the steps of a structured workout) as
    [offset s from the stream start, timer s, distance m, avg HR, max HR]: the athlete's numbers for each rep, so
    quality_execution() in build.py scores reps from them rather than from the 15 s rep_trace (added 2026-11-22: the
    trace read the 19 Nov 4×1 km as 4:10–4:23, the watch laps were 4:09–4:14). None without a FIT or with < 3 laps."""
    if start is None or (isinstance(path, Path) and not path.exists()):
        return None
    try:
        laps = fit_lite.read_laps(path if isinstance(path, bytes) else path.read_bytes())
    except (IndexError, KeyError, struct.error):
        return None
    out = [[round(l["start"] - start), round(l["timer"] or l["elapsed"], 1), round(l["dist"]) if l["dist"] is not None else None,
            l["avg_hr"], l["max_hr"]] for l in laps]
    return out if len(out) >= 3 else None


REP_HRR_TYPES = ("intervals", "tempo")  # runs whose laps are read for rep_recovery, whatever their date
LAPS_DROP = "fit_laps"  # $SPORTS_CACHE_DIR/fit_laps/*.fit: original files with the watch's laps (e.g. another brand's original FITs, whose
                        # Strava copies are a TCX with one lap), any file name, matched to a run by start time (LAPS_MATCH_S)
LAPS_MATCH_S = 120


def dropped_fits(cache: Path) -> list[tuple[int, bytes]]:
    """(first lap start, bytes) for every FIT in the LAPS_DROP folder that has laps."""
    out = []
    for p in sorted((cache / LAPS_DROP).glob("*.fit")) if (cache / LAPS_DROP).is_dir() else []:
        data = p.read_bytes()
        try:
            laps = fit_lite.read_laps(data)
        except (IndexError, KeyError, struct.error):
            print(f"warning: {p.name}: not a readable FIT")
            continue
        if laps and laps[0]["start"]:
            out.append((laps[0]["start"], data))
        else:
            print(f"warning: {p.name}: no laps")
    return out


def lap_file(run, stream, cache: Path, zf, files: dict, dropped) -> bytes | None:
    """The run's file with the watch's laps: the COROS FIT download, else a dropped original FIT starting within
    LAPS_MATCH_S of the stream, else the Strava export's FIT (COROS runs since Sep 2025 carry their laps there)."""
    p = cache / "fit" / f'{run["id"]}.fit'
    if p.exists():
        return p.read_bytes()
    start = stream.get("start")
    for t, data in dropped:
        if start is not None and abs(t - start) <= LAPS_MATCH_S:
            return data
    f = files.get(run["id"]) or ""
    if ".fit" in f:
        raw = zf.read(f)
        return gzip.decompress(raw) if f.endswith(".gz") else raw
    return None


REP_JOG_RATIO = 1.3   # a watch lap is a rep when the lap after it is this much slower (sec/km) …
REP_JOG_MIN_S = 55    # … and lasts long enough to read the HR HRR_S s after the rep (a 1' jog, timed by the watch)
REP_MIN_S = 30        # shorter laps are lap-button slips, not reps
REP_PEAK_WIN = (-15, 20)  # a rep's peak HR: the highest in this window around its end (HR lags the effort; on 45–70 s reps it
                          # keeps rising 15–20 s after: with +10 s, 7 of 107 reps read a negative drop, with +20 s 3)


def rep_recovery(laps, stream):
    """HR recovery between reps, from the watch's laps and the 1 s FIT stream (added 2026-12-06). COROS keeps its own
    post-activity HR recovery out of the MCP and the FIT (checked 2026-12-06), so this reads the recoveries inside
    the session instead. A rep = a lap of at least REP_MIN_S whose next lap lasts REP_JOG_MIN_S+ at REP_JOG_RATIO× its
    pace or slower (so warm-up, cool-down and the jogs themselves never count). Per rep: [lap index, timer s, m,
    sec/km, peak HR, HR HRR_S s after the rep's end, drop, jog sec/km over those HRR_S s]. The main set is the group of
    reps of the same time or distance (± 10 %) with the most time in it (main = their lap indices); drop = its median drop, fade = its last rep's drop minus
    the median of the others (negative = HR came down less at the end), fade_jog = its jog's sec/km minus theirs (on
    2026-12-01 the last 1 km rep's drop was 15 vs 26, but its jog was ~50 s/km faster). Jogging, not standing, so the drop also depends
    on the jog's pace: compare sessions of the same kind only. None without laps or with fewer than 2 reps in the main set."""
    if not laps or not stream or not stream.get("hr"):
        return None
    hr = {t: h for t, h in zip(stream["t"], stream["hr"]) if h is not None}
    dist = {t: d for t, d in zip(stream["t"], stream.get("d") or []) if d is not None}

    def near(m, t):
        return next((m[t + k] for k in (0, 1, -1, 2, -2, 3, -3) if t + k in m), None)

    reps = []
    for i, (a, b) in enumerate(zip(laps, laps[1:])):
        if not (a[1] and a[2] and b[1] and b[2]) or a[1] < REP_MIN_S or b[1] < REP_JOG_MIN_S:
            continue
        pa, pb = a[1] * 1000 / a[2], b[1] * 1000 / b[2]
        if pb < REP_JOG_RATIO * pa:
            continue
        end = round(a[0] + a[1])
        peak = max((hr[t] for t in range(end + REP_PEAK_WIN[0], end + REP_PEAK_WIN[1] + 1) if t in hr), default=None)
        after = near(hr, end + HRR_S)
        if peak is None or after is None:
            continue
        d0, d1 = near(dist, end), near(dist, end + HRR_S)
        jog = round(HRR_S * 1000 / (d1 - d0)) if d0 is not None and d1 is not None and d1 - d0 > 20 else None
        reps.append([i, round(a[1]), a[2], round(pa), peak, after, peak - after, jog])
    if not reps:
        return None
    groups = []
    for r in reps:
        g = next((g for g in groups if abs(r[2] - g[0][2]) <= 0.1 * g[0][2] or abs(r[1] - g[0][1]) <= 0.1 * g[0][1]), None)
        g.append(r) if g else groups.append([r])
    main = max(groups, key=lambda g: sum(r[1] for r in g))
    if len(main) < 2:  # a continuous tempo run reads as one "rep" before the cool-down: nothing to compare
        return None
    drops = [r[6] for r in main]
    out = {"reps": reps, "main": [r[0] for r in main], "main_n": len(main), "main_m": main[0][2], "main_s": main[0][1], "drop": st.median(drops),
           "peak": st.median(r[4] for r in main)}
    if len(main) >= 3:
        out["fade"] = drops[-1] - st.median(drops[:-1])
        jogs = [r[7] for r in main[:-1] if r[7]]
        if main[-1][7] and jogs:
            out["fade_jog"] = main[-1][7] - round(st.median(jogs))  # < 0: the last jog was faster, which alone lowers the drop
    return out


def main():
    export_dir = env_path("STRAVA_EXPORT_DIR")
    cache = env_path("SPORTS_CACHE_DIR") / "streams"
    runs = load_runs(export_dir)
    overrides = json.loads((DATA / "run_types.json").read_text())["runs"] if (DATA / "run_types.json").exists() else {}
    with open(export_dir / "activities.csv", newline="") as fh:
        files = {r["Activity ID"]: r["Filename"] for r in csv.DictReader(fh)}
    dropped = dropped_fits(cache.parent)
    zf = ExportFiles(export_dir)
    for run in runs:
        run["type"] = classify(run, overrides)
        # the run's stream: its own, else that of another source's copy of it (load_runs → alt_ids)
        sid = next((i for i in (run["id"], *run.get("alt_ids", [])) if (cache / f"{i}.json.gz").exists()), run["id"])
        stream = load_stream(cache, sid)
        if stream and len(stream.get("t", [])) > 60:
            run.update(analyse(run, stream))
            run["stream"] = stream.get("source")
            if run.get("elevation_gain") is None:  # a source without a summary climb (COROS's list, a folder file)
                run["elevation_gain"] = climb(stream.get("alt"))
            if "rep_trace" in run:
                laps = watch_laps(cache.parent / "fit" / f'{sid}.fit', stream.get("start"))
                if laps:
                    run["laps"] = laps
            if run["type"] in REP_HRR_TYPES and run["id"] not in REP_HRR_SKIP:
                laps = run.get("laps")
                if not laps and (data := lap_file({**run, "id": sid}, stream, cache.parent, zf, files, dropped)):
                    laps = watch_laps(data, stream.get("start"))
                hrr = rep_recovery(laps, stream) if laps else None
                if hrr:
                    run["rep_hrr"] = hrr
        else:
            run["stream"] = None
        if run["type"] == "easy" and run["id"] not in overrides:
            run["type"] = easy_or_steady(run.get("easy_share"))

    te = load_coros_te()
    attach_coros(runs, te)
    others = other_activities(cache.parent / "streams_other", te)
    (DATA / "activities.json").write_text(json.dumps({"generated": datetime.now(LOCAL_TZ).strftime("%Y-%m-%dT%H:%M"),
                                                      "activities": others}, ensure_ascii=False, separators=(",", ":")))

    slope = pooled_slope(runs)
    v150_pairs = {}
    for run in runs:
        pairs = run.pop("_pairs", [])
        sections = run.pop("_long", [])
        run["v150"] = v_at_150(pairs, slope)
        if not run["v150"] and (est := v150_estimate(sections, slope)):
            run["v150_est"] = est
        if not run["v150"] and run.get("hr_med"):
            run["v150_min"] = round(v150_minutes(pairs), 1)  # why there's no value: v150_why() in build/pages/common.py
        if run["v150"]:
            run["v150_min"] = round(v150_minutes(pairs))
            run["v150_rough"] = v150_minutes(pairs) < V150_ROUGH_MIN
            v150_pairs[run["id"]] = v150_pair_paces(pairs, slope)
        if run["stream"]:
            run["hr_at_pace"] = hr_at_pace(pairs, slope) if slope else {}

    watch = watch_sessions(export_dir)
    strength, other_sports = strength_sessions(cache.parent, watch) if MODULES.get("strength") else ([], watch_others(watch, set()))
    add_attempts(other_sports, watch, export_dir, cache.parent)
    other_sports = add_logged_days(other_sports)
    (DATA / "strength.json").write_text(json.dumps({"generated": datetime.now(LOCAL_TZ).strftime("%Y-%m-%dT%H:%M"), "sessions": strength,
                                                    "other_sports": other_sports},
                                                   ensure_ascii=False, separators=(",", ":")))

    out = {"generated": datetime.now(LOCAL_TZ).strftime("%Y-%m-%dT%H:%M"),
           "zones": ZONES, "zones_strava": STRAVA_ZONES, "ref_paces": REF_PACES, "hr_speed_slope": round(slope, 2) if slope else None,
           "shoes": load_shoes(), "runs": runs}
    (DATA / "runs.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    (DATA / "v150_pairs.json").write_text(json.dumps({"note": f"Generated by metrics.py: per run with a pace at {REF_HR} bpm, every steady point in the "
                                                      f"{REF_HR - REF_BAND}–{REF_HR + REF_BAND} bpm band shifted to {REF_HR} bpm (sec/km). Only read by v150_compare.py (pooled model).",
                                                      "runs": v150_pairs}, separators=(",", ":")))
    n_stream = sum(1 for r in runs if r["stream"])
    slope_txt = f"{slope:.1f} bpm per m/s" if slope else "none (too few runs with heart rate)"
    print(f"{len(runs)} runs, {n_stream} with streams, pooled slope {slope_txt}; "
          f"{sum(1 for r in runs if 'coros' in r)} matched to COROS TE, {len(others)} other activities; "
          f"{len(strength)} gym sessions, {sum(1 for x in strength if x['leg'])} leg sessions, {sum(1 for x in strength if x['hr'])} with watch HR; "
          f"{len(other_sports)} other sports sessions")


if __name__ == "__main__":
    main()
