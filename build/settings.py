"""The Settings dialog of server mode (serve.py, docs/server.md → Settings): which config.json keys the pages may
change, the checks before a change is written, config.json written in one fixed layout, and the change log.

    python3 settings.py            # what the dialog would get (GET api/settings), as JSON
    python3 settings.py --format   # rewrite config.json in the fixed layout, changing no value

Only the keys in FIELDS can be changed from the pages. The rest of config.json (sources, plugins, the athlete's extra
scripts, the server's own settings, run-name patterns, sports) runs code or changes how the data is read, so it stays
an edit by hand or by the agent. A change is checked (each value, the values against each other, the schema), and the
server then writes it after its git pull (apply()), refusing it when config.json changed meanwhile. Every change is
appended to data/settings_log.json with the reason the athlete gave, so the next review can tell a changed setting
from a change in fitness. Stdlib only; reads config.json from disk each time (serve.py keeps running across changes).
"""

import json
import re
import statistics
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import available_timezones

sys.dont_write_bytecode = True
import config  # noqa: E402
from config import ROOT  # noqa: E402
from validate import SCHEMAS, check  # noqa: E402

CONFIG = config._PATH
LOG = ROOT / "data" / "settings_log.json"
DEFAULT_PACES = ["7:00", "6:30", "6:00", "5:30", "5:00", "4:30", "4:00"]

GROUPS = [
    {"id": "hr", "name": "Heart rate", "desc": "Your heart-rate landmarks. They decide what counts as easy, how each run's load is split, and the zone charts."},
    {"id": "pace", "name": "Pace", "desc": "The pace landmarks behind the load buckets and the Fitness charts."},
    {"id": "body", "name": "Body & recovery", "desc": "Used by the load formula, the gym page and the morning readiness."},
    {"id": "shoes", "name": "Shoes", "desc": "When a running shoe turns amber, and when it should be replaced."},
    {"id": "display", "name": "Display", "desc": "How numbers and dates are shown. Nothing here changes a measurement."},
    {"id": "dates", "name": "Date ranges", "desc": "Where three of the longer views start. Move one when the data before it is too noisy to read "
     "(an old watch, the months before a chest strap) or too far back to be useful."},
]

# One entry per editable key. t: the control (int, num, pace, slider = a share shown in %, hour, month, enum, tz, date,
# paces, zones); u: the unit as stored (bpm, km, kg, h, s/km): the dialog shows distances, paces and weights in the
# athlete's units. warn: what else moves when it changes (shown once changed, and in the review). default: when the key
# may be left out of config.json; None = "not set", which means the fallback `unset` describes.
FIELDS = [
    {"k": "hr.rest", "g": "hr", "label": "Resting HR", "t": "int", "u": "bpm", "min": 30, "max": 100,
     "help": "Your morning resting heart rate. Only weights the load formula."},
    {"k": "hr.max", "g": "hr", "label": "Max HR", "t": "int", "u": "bpm", "min": 140, "max": 230,
     "help": "The highest you have seen, e.g. a hard race finish. Used by the load formula and the zone bar."},
    {"k": "hr.lthr", "g": "hr", "label": "Threshold HR (LTHR)", "t": "int", "u": "bpm", "min": 120, "max": 220,
     "help": "About your average heart rate over a hard 1-hour race. Splits moderate from hard in the load buckets.",
     "warn": "Every run's load split is recomputed, past weeks included."},
    {"k": "hr.lt1", "g": "hr", "label": "LT1 (aerobic threshold)", "t": "int", "u": "bpm", "min": 100, "max": 200,
     "help": "The easy limit: a run mostly at or below it counts as easy, and it splits low from high aerobic load.",
     "warn": "What counts as easy changes for every run, past ones too: the easy-run discipline numbers and weekly scores move."},
    {"k": "hr.zones", "g": "hr", "label": "Zones", "t": "zones",
     "help": "Drag the edges, or type the top of Z1–Z4; each zone starts 1 bpm above the one before. Zones only drive the "
             "time-in-zone charts; LT1 (above) decides what counts as easy.",
     "warn": "The zone charts and time-in-zone numbers are recomputed."},
    {"k": "hr.ref", "g": "hr", "label": "Reference HR", "t": "int", "u": "bpm", "min": 100, "max": 200, "default": None,
     "unset": "LT1 − 5, rounded down to 5",
     "help": "The N of “pace at N bpm”, the aerobic-fitness trend on Fitness. Pick it once.",
     "warn": "The whole pace-at-HR trend is recomputed. Frozen weekly values (data/v150_weekly.json) and a pace aim in the plan stay at the old heart rate."},
    {"k": "easy_share", "g": "hr", "label": "Easy share", "t": "slider", "min": 0.5, "max": 1, "step": 0.05, "default": 0.8,
     "help": "A run counts as easy when at least this much of its heart-rate time is at or below LT1.",
     "warn": "Runs are sorted into easy and steady again, past ones too: the easy-run discipline numbers move."},
    {"k": "threshold_pace_s_per_km", "g": "pace", "label": "Threshold pace", "t": "pace", "u": "s/km", "min": 150, "max": 600,
     "help": "About your 1-hour race pace. Running faster than this counts as anaerobic in the load buckets.",
     "warn": "Every run's load split is recomputed, past weeks included."},
    {"k": "ref_paces", "g": "pace", "label": "Paces on “HR at fixed paces”", "t": "paces", "default": DEFAULT_PACES,
     "help": "The lines of that chart on Fitness. Under them, your running over the last 12 months by pace: a pace with "
             "little running near it gives a thin, jumpy line."},
    {"k": "sex", "g": "body", "label": "Sex", "t": "enum", "opts": [["male", "Male"], ["female", "Female"]], "default": "male",
     "help": "Only the weighting in the load formula (Morton's TRIMP).", "warn": "Every run's load is recomputed."},
    {"k": "body_weight_kg", "g": "body", "label": "Body weight", "t": "num", "u": "kg", "min": 30, "max": 200, "step": 0.5,
     "default": None, "unset": "not set: bodyweight lifts count only the added weight",
     "help": "Added to bodyweight lifts such as pull-ups."},
    {"k": "short_night_h", "g": "body", "label": "Short night", "t": "num", "u": "h", "min": 3, "max": 9, "step": 0.5, "default": 6,
     "help": "A night under this makes the morning's readiness at least amber."},
    {"k": "shoes.warn_km", "g": "shoes", "label": "Amber from", "t": "int", "u": "km", "min": 50, "max": 3000, "step": 50, "default": 600,
     "help": "A shoe turns amber here."},
    {"k": "shoes.limit_km", "g": "shoes", "label": "Replace at", "t": "int", "u": "km", "min": 50, "max": 3000, "step": 50, "default": 700,
     "help": "A shoe turns red here, and the overview says to replace it."},
    {"k": "units", "g": "display", "label": "Units", "t": "enum", "opts": [["metric", "km, kg"], ["imperial", "mi, lb"]], "default": "metric",
     "help": "Only how numbers are shown. Settings and data stay metric.", "warn": "Every page is rebuilt in the new units."},
    {"k": "timezone", "g": "display", "label": "Time zone", "t": "tz",
     "help": "Local dates and times of your activities and sleep.",
     "warn": "Activities near midnight may move to another day."},
    {"k": "season_start_month", "g": "display", "label": "Season starts in", "t": "month", "default": 9,
     "help": "Running seasons go from this month to the one before it (2025/26)."},
    {"k": "day_starts_h", "g": "display", "label": "Day starts at", "t": "hour", "min": 0, "max": 8, "default": 4,
     "help": "A gym or other-sport session started before this hour counts as the previous day, like sleep."},
    {"k": "recent_from", "g": "dates", "label": "Recent views", "t": "date", "default": None, "unset": "not set: from your first run",
     "help": "Where the views that need clean heart rate start, as months to compare.",
     "uses": ["Fitness: pace at the reference HR", "Load: the long windows and the monthly mix", "History: breaks and long runs",
              "Races: trail efforts"]},
    {"k": "drift_from", "g": "dates", "label": "Drift chart", "t": "date", "default": None, "unset": "not set: the same as Recent views",
     "help": "Where the drift chart starts. Drift needs long steady runs with good heart rate.",
     "uses": ["Fitness: drift on long runs"]},
    {"k": "calendar_from", "g": "dates", "label": "Calendar", "t": "date", "default": None, "unset": "not set: two seasons back",
     "help": "The first month of the calendar of every day's training.",
     "uses": ["Overview: the calendar"]},
]
BY_KEY = {f["k"]: f for f in FIELDS}


class Conflict(Exception):
    """config.json changed since the dialog read it."""


# ── reading and writing config.json ───────────────────────────────────────────────────────────────────────────────

def read() -> dict:
    return json.loads(CONFIG.read_text())


def get(cfg: dict, key: str):
    for part in key.split("."):
        if not isinstance(cfg, dict) or part not in cfg:
            return None
        cfg = cfg[part]
    return cfg


def put(cfg: dict, key: str, value):
    """Set a dotted key; None removes it (the default then applies)."""
    *path, last = key.split(".")
    for part in path:
        cfg = cfg.setdefault(part, {})
    if value is None:
        cfg.pop(last, None)
    else:
        cfg[last] = value


def value(cfg: dict, key: str):
    """The value the dialog shows: the one set, else the default (None = not set)."""
    v = get(cfg, key)
    return BY_KEY[key].get("default") if v is None else v


WIDTH = 120


def dumps(obj) -> str:
    """config.json's layout: two-space indent, and any list or object that fits in WIDTH characters on one line."""
    def fmt(v, ind, used=0, top=False):  # used: characters already on the line before v (its key)
        one = json.dumps(v, ensure_ascii=False)
        if not isinstance(v, (dict, list)) or not v or (not top and used + len(one) <= WIDTH):
            return one
        pad = " " * (ind + 2)
        if isinstance(v, dict):
            items = []
            for k, x in v.items():
                head = f"{pad}{json.dumps(k, ensure_ascii=False)}: "
                items.append(head + fmt(x, ind + 2, len(head)))
            return "{\n" + ",\n".join(items) + "\n" + " " * ind + "}"
        return "[\n" + ",\n".join(pad + fmt(x, ind + 2, len(pad)) for x in v) + "\n" + " " * ind + "]"
    return fmt(obj, 0, top=True) + "\n"


def write(cfg: dict):
    tmp = CONFIG.with_suffix(".json.tmp")
    tmp.write_text(dumps(cfg))
    tmp.replace(CONFIG)


# ── checks ────────────────────────────────────────────────────────────────────────────────────────────────────────

PACE_RE = re.compile(r"^\d{1,2}:[0-5]\d$")


def bad_value(f: dict, v) -> str | None:
    """Why v can't be this field's value, or None."""
    t = f["t"]
    if v is None:
        return None if "default" in f else "can't be left empty"
    num = isinstance(v, (int, float)) and not isinstance(v, bool)
    if t in ("int", "hour", "pace", "month") and not (num and float(v).is_integer()):
        return "must be a whole number"
    if t in ("num", "slider") and not num:
        return "must be a number"
    if t == "month" and not 1 <= v <= 12:
        return "must be a month (1–12)"
    if "min" in f and num and not f["min"] <= v <= f["max"]:
        return f"must be between {f['min']} and {f['max']}"
    if t == "enum" and v not in [o[0] for o in f["opts"]]:
        return "isn't one of the choices"
    if t == "tz" and v not in available_timezones():
        return "isn't a known time zone"
    if t == "date":
        try:
            date.fromisoformat(v)
        except (TypeError, ValueError):
            return "must be a date (YYYY-MM-DD)"
    if t == "paces":
        if not isinstance(v, list) or not 1 <= len(v) <= 12 or not all(isinstance(p, str) and PACE_RE.match(p) for p in v):
            return "must be 1 to 12 paces written m:ss"
    if t == "zones":
        ok = (isinstance(v, list) and len(v) == 5 and all(isinstance(z, list) and len(z) == 2 and all(isinstance(x, int) for x in z) for z in v)
              and v[0][0] == 0 and v[4][1] == 999 and all(v[i + 1][0] == v[i][1] + 1 and v[i][0] < v[i][1] for i in range(5)))
        if not ok:
            return "must be five zones, each starting 1 bpm above the one before"
    return None


def problems(cfg: dict) -> dict:
    """The values against each other: {key: problem}."""
    v = lambda k: value(cfg, k)  # noqa: E731
    out = {}
    if v("hr.rest") >= v("hr.lt1"):
        out["hr.rest"] = f"must be below LT1 ({v('hr.lt1')})"
    if v("hr.lt1") >= v("hr.lthr"):
        out["hr.lt1"] = f"must be below LTHR ({v('hr.lthr')})"
    if v("hr.lthr") > v("hr.max"):
        out["hr.lthr"] = f"can't be above max HR ({v('hr.max')})"
    if v("hr.zones")[3][1] >= v("hr.max"):
        out["hr.zones"] = f"Z4 must end below max HR ({v('hr.max')})"
    if v("shoes.warn_km") >= v("shoes.limit_km"):
        out["shoes.warn_km"] = f"must be below “Replace at” ({v('shoes.limit_km')})"
    return out


def check_changes(changes: dict, was: dict) -> tuple[dict, dict]:
    """(the config with the changes, {key: problem}); a key that isn't editable here is a problem too."""
    cfg = read()
    errs = {}
    for k, v in changes.items():
        f = BY_KEY.get(k)
        if not f:
            errs[k] = "can't be changed from the pages"
            continue
        if k not in was:
            errs[k] = "missing the value it replaces"
            continue
        if why := bad_value(f, v):
            errs[k] = why
            continue
        if f["t"] == "paces":  # slowest first, no repeats
            secs = sorted({int(p.split(":")[0]) * 60 + int(p.split(":")[1]) for p in v}, reverse=True)
            v = [f"{s // 60}:{s % 60:02d}" for s in secs]
        put(cfg, k, v if v != f.get("default") or get(cfg, k) is not None else None)
    if not errs:
        errs = problems(cfg)
        errs |= {"config": e for e in check(cfg, json.loads((SCHEMAS / "config.json").read_text()), "config.json", [])[:1]}
    return cfg, errs


def apply(changes: dict, was: dict, why: str, out=None) -> list[dict]:
    """Write the changes (after serve.py's git pull) and log them. Raises Conflict when a value changed meanwhile."""
    before = read()
    moved = [k for k in changes if k in BY_KEY and value(before, k) != was.get(k)]
    if moved:
        raise Conflict("config.json changed since the dialog opened (" + ", ".join(moved) + "): reopen it and try again")
    cfg, errs = check_changes(changes, was)
    if errs:
        raise ValueError("; ".join(f"{k}: {e}" for k, e in errs.items()))
    done = [{"key": k, "from": value(before, k), "to": value(cfg, k)} for k in changes if value(before, k) != value(cfg, k)]
    write(cfg)
    log = json.loads(LOG.read_text()) if LOG.exists() else {"changes": []}
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    log["changes"] += [{"at": stamp, **d, **({"why": why.strip()} if why and why.strip() else {})} for d in done]
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n")
    if out:
        out.write("── settings: " + ", ".join(f"{d['key']} {d['from']} → {d['to']}" for d in done) + "\n")
        out.flush()
    return done


def summary(done: list[dict]) -> str:
    """The commit message."""
    short = lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else str(v)  # noqa: E731
    return "settings: " + ", ".join(f"{d['key']} {short(d['from'])}→{short(d['to'])}" for d in done)


# ── what the dialog shows next to the values: the athlete's own data ──────────────────────────────────────────────

def _json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def data_view(cfg: dict) -> dict:
    """Hints from the athlete's data (only those the data can give), the pace histogram, monthly running, shoes."""
    runs_doc = _json(ROOT / "data" / "runs.json") or {}
    runs = runs_doc.get("runs", [])
    today = date.today()
    day = lambda r: date.fromisoformat(r["start_local"][:10])  # noqa: E731
    hints, out = {}, {}
    recent = [r for r in runs if day(r) >= today - timedelta(days=730)]
    if top := max((r for r in recent if r.get("max_hr") and r["max_hr"] < 230), key=lambda r: r["max_hr"], default=None):
        hints["hr.max"] = {"value": int(top["max_hr"]), "text": "Highest in the last 2 years", "name": top["name"], "date": top["start_local"][:10]}
    tens = [r for r in recent if r.get("type") == "race" and 9500 <= r["distance"] <= 10600 and r.get("avg_hr")]
    if tens:
        hs = [r["avg_hr"] for r in tens]
        ps = [r["moving_time"] / r["distance"] * 1000 for r in tens]
        hints["hr.lthr"] = {"text": f"Your {len(tens)} 10K race{'s' if len(tens) > 1 else ''} in the last 2 years averaged", "range": [round(min(hs)), round(max(hs))]}
        hints["threshold_pace_s_per_km"] = {"text": f"Your {len(tens)} 10K race{'s' if len(tens) > 1 else ''} in the last 2 years", "pace": [round(min(ps)), round(max(ps))]}
    days = (_json(ROOT / "data" / "health.json") or {}).get("days", [])
    rhr = [d["rhr"] for d in days if d.get("rhr") and d["date"] >= (today - timedelta(days=30)).isoformat()]
    if len(rhr) >= 7:
        hints["hr.rest"] = {"value": round(statistics.mean(rhr)), "text": "30-day average from your watch"}
    hist = {}
    for r in runs:
        if day(r) >= today - timedelta(days=365):
            for s in r.get("splits") or []:
                if s and s[0] and 150 <= s[0] < 600:
                    b = int(s[0] // 10 * 10)
                    hist[b] = hist.get(b, 0) + 1
    months = {}
    for r in runs:
        m = months.setdefault(r["start_local"][:7], [0.0, 0.0])
        m[0 if r.get("avg_hr") else 1] += r["distance"] / 1000
    out["hist"] = sorted(hist.items())
    out["months"] = [[m, round(a), round(b)] for m, (a, b) in sorted(months.items())]
    out["first"] = runs[0]["start_local"][:10] if runs else None
    out["shoes"] = [{"name": s["name"], "km": round(s["total_m"] / 1000)} for s in runs_doc.get("shoes", []) if not s.get("retired")]
    out["hints"] = hints
    return out


def hand_only(cfg: dict) -> list[list[str]]:
    """What the dialog lists as not editable here, with a short description of what's set."""
    src = cfg.get("sources") or cfg.get("modules") or {}
    n = lambda x, one, many: f"{len(x)} {one if len(x) == 1 else many}" if x else "none"  # noqa: E731
    return [
        ["Data sources", ", ".join(f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in src.items()) or "none"],
        ["Plugins", ", ".join(cfg.get("plugins", [])) or "none"],
        ["Extra scripts", ", ".join(cfg.get("refresh", [])) or "none"],
        ["Run names", f"how race, long, easy, intervals and tempo runs are recognised from their names ({n(cfg.get('run_names', {}), 'pattern', 'patterns')})"],
        ["Sports", "how other activities are sorted, and team sports in the load"],
        ["Rep traces", "from when quality runs keep their per-rep trace (rep_trace_from), for the weekly score"],
        ["Pages and links", f"{n(cfg.get('analyses', []), 'analysis', 'analyses')}, {n(cfg.get('links', []), 'link', 'links')}"],
        ["Zones", "the zone note, and the comparison set (hr.note, hr.zones_compare)"],
        ["Server", "address, the agent refresh, git sync"],
    ]


def snapshot() -> dict:
    """Everything the dialog needs (GET api/settings)."""
    cfg = read()
    cmp = (cfg.get("hr") or {}).get("zones_compare") or {}
    log = (_json(LOG) or {}).get("changes", [])
    return {"groups": GROUPS, "fields": FIELDS,
            "values": {f["k"]: value(cfg, f["k"]) for f in FIELDS},
            "set": [f["k"] for f in FIELDS if get(cfg, f["k"]) is not None],
            "units": cfg.get("units", "metric"), "git_sync": bool((cfg.get("server") or {}).get("git_sync")),
            "zones_compare": {"label": cmp.get("label", ""), "zones": cmp["zones"]} if cmp.get("zones") else None,
            "timezones": sorted(available_timezones()),
            "log": log[-50:][::-1], "hand": hand_only(cfg), "data": data_view(cfg)}


def main():
    if "--format" in sys.argv:
        cfg = read()
        write(cfg)
        assert read() == cfg
        print(f"rewrote {CONFIG} in the fixed layout (no value changed)")
        return
    print(json.dumps(snapshot(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
