"""The athlete's settings: ../config.json (see config.example.json for every key).

Everything personal that the metrics and pages depend on (heart-rate zones, thresholds, timezone, how runs are named)
is read from there, so the engine itself holds no athlete-specific numbers. Values are exposed as module constants.
"""

import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

# The project folder: config.json, data/ and the generated pages. SPORTS_ROOT if set; else the engine's own folder, or
# its parent when the engine sits inside a project (e.g. a git submodule at <project>/engine/: no config.json in the
# engine, one in the parent).
_ENGINE = Path(__file__).resolve().parent.parent
_INSIDE = not (_ENGINE / "config.json").exists() and (_ENGINE.parent / "config.json").exists()
ROOT = Path(os.environ.get("SPORTS_ROOT") or (_ENGINE.parent if _INSIDE else _ENGINE)).resolve()
_PATH = Path(os.environ.get("SPORTS_CONFIG") or ROOT / "config.json")  # SPORTS_CONFIG: another config (tests, demo)
if not _PATH.exists():
    sys.exit(f"{_PATH} is missing: this project isn't set up yet. Ask your agent to set up pacecraft "
             "(skills/sports-setup); by hand: copy config.example.json to config.json and fill it in (docs/config.md)")
CFG = json.loads(_PATH.read_text())

# Where the archive and the stream cache are: the environment, else folders in the project (ignored by git). The
# archive is Strava's (strava-export/) or, without one, the table import_files.py makes from activity-files/.
# An isolated project (config.json → isolated: the demo, test copies) ignores those variables and refresh.py makes no
# API pulls for it: otherwise a shell set up for the athlete's own project would feed their data into it.
ISOLATED = bool(CFG.get("isolated"))
_ENV = {} if ISOLATED else os.environ
_STRAVA, FILES_DIR = ROOT / "strava-export", Path(_ENV.get("ACTIVITY_FILES_DIR") or ROOT / "activity-files")
# No archive yet (a new athlete waiting for Strava's email) counts as activity files too: import_files.py makes an empty
# table, and the runs come from the Strava MCP's snapshots until the history arrives.
FROM_FILES = not _ENV.get("STRAVA_EXPORT_DIR") and not (_STRAVA / "activities.csv").exists()
EXPORT_DIR = Path(_ENV.get("STRAVA_EXPORT_DIR") or (FILES_DIR if FROM_FILES else _STRAVA)).resolve()
CACHE_DIR = Path(_ENV.get("SPORTS_CACHE_DIR") or ROOT / ".cache").resolve()


def require_export():
    """Stop with a clear message when the Strava archive isn't where it should be."""
    if FROM_FILES and not (EXPORT_DIR / "activities.csv").exists():
        sys.exit(f"Activity files in {EXPORT_DIR} not imported yet: run build/import_files.py (refresh.py does it)")
    if not (EXPORT_DIR / "activities.csv").exists():
        sys.exit(f"No Strava archive in {EXPORT_DIR}: unzip your Strava export there (activities.csv + activities/), "
                 "or set STRAVA_EXPORT_DIR to where it is, or put your watch's activity files in activity-files/ (SETUP.md)")

UNITS = CFG.get("units", "metric")  # metric | imperial: only how numbers are shown; data and this config stay metric
IMPERIAL = UNITS == "imperial"
KM_PER_UNIT = 1.609344 if IMPERIAL else 1  # km in one displayed distance unit
DIST_U, PACE_U = ("mi", "/mi") if IMPERIAL else ("km", "/km")
FT_PER_M = 3.28084 if IMPERIAL else 1  # displayed elevation unit per metre
ELEV_U = "ft" if IMPERIAL else "m"
# trail measures: climbing per distance (1 m per km = 5.28 ft per mile), climbing speed, and effort-distance
# (distance + climbing as one distance: docs/metrics.md → Races and trail)
GRADE_K, GRADE_U = (5.28, "ft/mi") if IMPERIAL else (1, "m/km")
VAM_U = "ft/h" if IMPERIAL else "m/h"
EFF_U = "effort-mi" if IMPERIAL else "effort-km"
LB_PER_KG = 2.20462 if IMPERIAL else 1  # displayed weight unit per kg (Hevy logs kg)
WEIGHT_U = "lb" if IMPERIAL else "kg"
LOCAL_TZ = ZoneInfo(CFG["timezone"])
DAY_STARTS_H = CFG.get("day_starts_h", 4)  # sessions started before this hour count as the previous day
# Where the "recent" views start (older HR / GPS too noisy to read) and the drift chart starts: ISO dates; "" = all the data
RECENT_FROM = CFG.get("recent_from", "")
ATHLETE_FILE = CFG.get("athlete_file", "ATHLETE.md")  # the athlete's notes (zones evidence, context, decisions)
DRIFT_FROM = CFG.get("drift_from", "")
SEASON_START = CFG.get("season_start_month", 9)  # running seasons run from this month to the one before it
CAL_FROM = date.fromisoformat(CFG["calendar_from"]) if CFG.get("calendar_from") else None

_hr = CFG["hr"]
HR_REST, HR_MAX = _hr["rest"], _hr["max"]
LT1, LTHR = _hr["lt1"], _hr["lthr"]
# "Pace at REF_HR bpm": the aerobic-fitness trend, from steady running within REF_BAND of it. A round number a little
# under LT1 (default: LT1 − 5, rounded down to 5), so easy runs give plenty of steady minutes near it. Pick it once.
REF_HR = _hr.get("ref") or 5 * ((LT1 - 5) // 5)
REF_BAND = 15
V150_NEED_MIN = 3  # minutes of steady running in that band a run needs to get a pace at REF_HR at all
ZONES = [tuple(z) for z in _hr["zones"]]
_cmp = _hr.get("zones_compare") or {}
ZONES_COMPARE = [tuple(z) for z in _cmp.get("zones", [])]
ZONES_COMPARE_LABEL = _cmp.get("label", "")
ZONES_COMPARE_NOTE = _cmp.get("note", "a second set kept for comparison")
ZONES_NOTE = _hr.get("note", "")  # how the zones were estimated (HTML, shown under the Zone definitions table)

THRESHOLD_SPEED = 1000 / CFG["threshold_pace_s_per_km"]  # m/s
EASY_SHARE = CFG.get("easy_share", 0.80)  # share of HR time at or below LT1 for an easy run to count as easy
REF_PACES = CFG.get("ref_paces", ["7:00", "6:30", "6:00", "5:30", "5:00", "4:30", "4:00"])
REP_TRACE_FROM = CFG.get("rep_trace_from", "2000-01-01")

# How the athlete names runs: a run's type comes from its name first (then heart rate decides easy vs steady)
_NAME_DEFAULTS = {"race": r"\brace\b|^\s*\d+(?:[.,]\d+)?K\s", "long": r"\blong\b", "easy": r"easy|recovery|z2|shakeout|strides",
                  "intervals": r"repeat|interval|sprint|fartlek|\d+\s?x\s?\d+|hills", "tempo": r"tempo|threshold|progressive"}
RUN_NAME_RULES = {k: re.compile(CFG.get("run_names", {}).get(k, v), re.I) for k, v in _NAME_DEFAULTS.items()}

SHOE_LIMIT_KM = CFG.get("shoes", {}).get("limit_km", 700)
SHOE_WARN_KM = CFG.get("shoes", {}).get("warn_km", 600)
BODYWEIGHT_KG = CFG.get("body_weight_kg")
SHORT_NIGHT_H = CFG.get("short_night_h", 6)
# Banister TRIMP weighting (Morton 1990): 0.64 · e^(1.92 x) for men, 0.86 · e^(1.67 x) for women (config.json → sex)
TRIMP_A, TRIMP_B = (0.86, 1.67) if CFG.get("sex") == "female" else (0.64, 1.92)


def _sources() -> dict[str, list[str]]:
    """config.json → sources: {capability: [connector, …]} (build/sources/, docs/connectors.md). A project that still
    has the older `modules` gets what it meant: Strava's MCP for new runs and shoes, COROS's or intervals.icu for health.
    The history is never set: it's the Strava archive when there is one, else the activity-file folder."""
    if "sources" in CFG:
        out = {k: v if isinstance(v, list) else [v] for k, v in CFG["sources"].items()}
    else:
        mods = CFG.get("modules", {})
        out = {"activities": ["strava_mcp"], "gear": ["strava_mcp"]}
        if mods.get("recovery") == "coros":
            out |= {"fit_files": ["coros_mcp"], "training_effect": ["coros_mcp"], "other_sports": ["coros_mcp", "strava_mcp"],
                    "wellness": ["coros_mcp"], "workouts_out": ["coros_mcp"]}
        elif mods.get("recovery") == "intervals":
            out["wellness"] = ["intervals"]
        if mods.get("strength") == "hevy":
            out["strength"] = ["hevy"]
    out["history"] = ["files" if FROM_FILES else "strava_archive"]
    return out


SOURCES = _sources()
# The optional pages and where their data comes from, as the pages ask it: {"strength": "hevy", "recovery": "coros"};
# missing = off (the page isn't built). Derived from SOURCES: the first connector of strength and of wellness.
MODULES = {k: {"coros_mcp": "coros"}.get(v[0], v[0]) for k, v in (("strength", SOURCES.get("strength")), ("recovery", SOURCES.get("wellness"))) if v}
SPORTS = CFG.get("sports", {})  # other sports: how watch recordings map to sports, which count as load, day logs, calendar
DAY_LOG_SOURCE = SPORTS.get("day_logs", {}).get("source", "a log")  # the app the day logs come from, as the pages name it
CALENDAR_SPORTS = SPORTS.get("calendar", {})  # other sports shown on the overview calendar: {sport: abbreviation}
