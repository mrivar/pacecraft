"""Shared by every page: data loading, the slots that plugins and insights.json fill, formatting helpers, health merge."""

import collections
import importlib.util
import math
import json
import re
import statistics as st
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from html import escape

from config import ATHLETE_FILE, CFG, EFF_U, REF_BAND, REF_HR, V150_NEED_MIN, DRIFT_FROM, MODULES, RECENT_FROM, ROOT, TRIMP_A, TRIMP_B, DIST_U, EASY_SHARE, ELEV_U, FT_PER_M, IMPERIAL, KM_PER_UNIT, LB_PER_KG, LT1, LTHR, PACE_U, SEASON_START, SHOE_LIMIT_KM, SHOE_WARN_KM, WEIGHT_U, ZONES, ZONES_COMPARE
from phases import Phases
import template


DATA = ROOT / "data"


def load_data(name, default):
    """data/<name> as JSON, or default when the athlete hasn't got that file."""
    f = DATA / name
    return json.loads(f.read_text()) if f.exists() else default


RUNS_DOC = json.loads((DATA / "runs.json").read_text())  # metrics.py: the one file every page needs
RUNS = RUNS_DOC["runs"]
RUN_IDS = {r["id"] for r in RUNS}
# the "recent" views (config.json → recent_from, else the first run's month): RECENT for start_local comparisons
_FIRST = min((r["start_local"][:7] for r in RUNS), default=date.today().isoformat()[:7])
RECENT_D = date.fromisoformat(RECENT_FROM or _FIRST + "-01")
RECENT = RECENT_D.isoformat()
DRIFT = DRIFT_FROM or RECENT  # the drift chart's start


def activity_url(i) -> str | None:
    """An activity's page at its source, from its id: Strava (digits), intervals.icu (i…); None for the others
    (imported files, COROS's own list: no public page)."""
    i = str(i or "")
    if i.isdigit():
        return f"https://www.strava.com/activities/{i}"
    if re.fullmatch(r"i\d+", i):
        return f"https://intervals.icu/activities/{i}"
    return None


def run_link(i, text) -> str:
    """A run's name as a link to its page (run.html, pages/run.py); plain text when the run isn't in the data."""
    return f'<a class="runl" href="run.html#{escape(str(i))}">{escape(text)}</a>' if str(i) in RUN_IDS else escape(text)


def since_txt(d) -> str:
    """"2023" for 1 Jan 2023, else "June 2023" (from a date or an ISO string)."""
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return str(d.year) if (d.month, d.day) == (1, 1) else d.strftime("%B %Y")


RECENT_TXT = since_txt(RECENT_D)  # "Since {RECENT_TXT}"
RACES_DOC = load_data("races.json", {"races": [], "goals": []})
PLAN = {"weeks": [], **load_data("plan.json", {})}  # no plan yet: the analysis pages still work
PHASES = Phases(PLAN)  # what applies in each phase: names, load targets, leg days (phases.py)
for _w in PLAN["weeks"]:  # optional week fields (schemas/plan.json) get their defaults here, once
    for _k, _v in (("deload", False), ("legs", "none"), ("legs_b", None), ("note", ""), ("tag", "")):
        _w.setdefault(_k, _v)
    _w.setdefault("long_km", max((x.get("km") or 0 for v in _w["days"].values() for x in v if x["t"] in ("long", "race")), default=0))
_obs = load_data("observations.json", {"entries": []})
OBS = _obs["entries"]
OBS_BODY_TAGS = _obs.get("body_tags", [])  # body-part tags (e.g. "knee") that sit with illness and pain
REVIEWS = load_data("reviews.json", {"entries": []})["entries"]
STRENGTH_REVIEWS = load_data("strength_reviews.json", {"entries": []})["entries"]  # one per /sports-strength-review, newest first
OTHER = load_data("activities.json", {"activities": []})["activities"]
STRENGTH_DOC = load_data("strength.json", {})
STRENGTH = STRENGTH_DOC.get("sessions", [])
# The gym app(s) the sessions came from, as the pages name them ("Hevy", "Strong and Hevy"): most sessions first
_apps = collections.Counter(x.get("app") or "Hevy" for x in STRENGTH)  # sessions from before `app` existed were Hevy's
GYM_APP = " and ".join(a for a, _ in _apps.most_common()) or "your gym app"
OTHER_SPORTS = STRENGTH_DOC.get("other_sports", [])


# Personal data the pages show (written by hand or by the review skills; no athlete data lives in this code)
_sp = load_data("strength_plans.json", {"plans": []})
STRENGTH_PLANS = _sp["plans"]  # oldest first; the last is the current plan
STRENGTH_ORDER = _sp.get("order", [])  # routine keys in the order of the routine buttons (plan.html → Gym); others after


def routine_key(name):
    """A strength-plan routine's key from its name ("Full body A · Heavy" → "full-body-a"): the picker's buttons, #r-<key>
    links and strength_plans.json → schedule / legs use it."""
    return re.sub(r"[^a-z0-9]+", "-", name.split(" · ")[0].lower()).strip("-")


def strength_plan_for(monday):
    """The strength plan in force in the week starting `monday` (ISO date): the latest entry set on or before its Sunday, or None."""
    sunday = (date.fromisoformat(monday) + timedelta(days=6)).isoformat()
    return next((p for p in reversed(STRENGTH_PLANS) if p["date"] <= sunday), None)
_breaks = load_data("breaks.json", {})
BREAK_CONTEXT = _breaks.get("notes", {})  # {date inside a break: what happened}
BREAKS_FROM = date.fromisoformat(_breaks.get("from", "2000-01-01"))  # the breaks strip starts here
_shoes = load_data("shoes.json", {"shoes": {}})["shoes"]
SHOE_STYLE = {k: (v["colour"][0], v["colour"][1], v.get("stripes")) for k, v in _shoes.items()}  # (light, dark, stripes)
SHOE_RING = {k: tuple(v["ring"]) for k, v in _shoes.items() if v.get("ring")}  # (light ring, dark ring)
LEG_ROUTINES = PLAN.get("leg_routines", [])  # same shape as the routines in strength_plans.json, plus intro / after (HTML)
# pace at the reference HR to aim for (plan.json → aims.v150 {pace_s, warn_s, by}): good at or under pace_s, amber to warn_s
_aim = PLAN.get("aims", {}).get("v150") or {}
V150_AIM, V150_WARN, V150_BY = _aim.get("pace_s"), _aim.get("warn_s", (_aim.get("pace_s") or 0) + 20), _aim.get("by", "")
CHECKPOINTS = PLAN.get("checkpoints", [])  # [{date, name}]: dated decisions shown with the race countdowns
# other HR sports in the load balance (config.json → sports.load), for the sentences that name what counts
LOAD_SPORTS = [v["name"] for v in CFG.get("sports", {}).get("load", {}).values()]
RUNS_AND = "Runs" + "".join(f" and {x}" for x in LOAD_SPORTS)  # "Runs and football"
RUNS_PLUS = " + ".join(["runs"] + LOAD_SPORTS)  # "runs + football"
# Team sports that affect running (config.json → sports.load): what the plan, calendar and reviews call them. Each may set
# label, emoji, abbr (calendar code) and days (weekdays it can take instead of a run, e.g. ["tue"]); known names default.
_TEAM_NAMES = {"football": ("Football", "⚽", "Fb"), "basketball": ("Basketball", "🏀", "Bb"), "handball": ("Handball", "🤾", "Hb"),
               "rugby": ("Rugby", "🏉", "Rg"), "volleyball": ("Volleyball", "🏐", "Vb"), "hockey": ("Hockey", "🏑", "Hk"),
               "tennis": ("Tennis", "🎾", "Tn"), "padel": ("Padel", "🎾", "Pd")}
TEAM = {}
for _v in CFG.get("sports", {}).get("load", {}).values():
    _lab, _emo, _abbr = _TEAM_NAMES.get(_v["name"], (_v["name"].capitalize(), "🏅", _v["name"][:2].capitalize()))
    TEAM[_v["name"]] = {"label": _v.get("label", _lab), "emoji": _v.get("emoji", _emo), "abbr": _v.get("abbr", _abbr),
                        "days": _v.get("days", []), "play_hr": _v.get("play_hr"), "play_min_s": _v.get("play_min_s", 60)}


def team_txt(names=None, sep=" or ") -> str:
    """The team sports' names for a sentence: "football", "football or basketball"."""
    return sep.join(TEAM[n]["label"].lower() for n in (names or TEAM))


# ── slots: named places on a page where data/insights.json and plugins add content ───────────────────────────
# A page calls slot(page, name) where something personal may go. insights.json entries {page, slot, kind, title, html}
# (written by hand or by the review skills) become boxes there; then every plugin (config.json → plugins, Python files
# with SLOTS = {(page, name): fn}) is asked: fn(api) returns HTML, or {"html", "data", "script"} to add chart data
# to the page's DATA and chart code to its script. api = pages/api.py, the only engine names a plugin may use.
# A plugin that fails (wrong REQUIRES, an import error, an exception) is skipped: the build goes on, a warning box
# takes its place on the page and build.py lists it at the end (PLUGIN_PROBLEMS).
INSIGHTS = load_data("insights.json", {"entries": []})["entries"]
EXTRA = defaultdict(lambda: {"data": {}, "script": []})  # per page: what plugins added to DATA and the script
SLOT_NAMES = defaultdict(list)  # per page: every slot it offers, in page order (build.py --slots)
PLUGIN_PROBLEMS = []  # (plugin file, page or None, message), in the order they happened
_SKIPPED = []  # (plugin file, pages it would have filled (None: unknown, shown on the overview), message)


def _skip(name, pages, msg):
    _SKIPPED.append((name, pages, msg))
    PLUGIN_PROBLEMS.append((name, None, msg))


def load_plugins():
    from . import api
    out = []
    for rel in CFG.get("plugins", []):
        path = ROOT / rel
        try:
            spec = importlib.util.spec_from_file_location(f"plugin_{path.stem}", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception as e:  # noqa: BLE001: any failure in someone else's code
            _skip(path.name, None, f"it failed to load ({type(e).__name__}: {e})")
            continue
        pages = sorted({pg for pg, _ in getattr(mod, "SLOTS", {})} | ({"plan.html"} if getattr(mod, "ROUTINES", None) else set()))
        req = getattr(mod, "REQUIRES", None)
        if req != api.VERSION:
            why = "it declares no REQUIRES" if req is None else f"it needs plugin API {req}"
            _skip(path.name, pages, f"{why}; this engine has plugin API {api.VERSION} (docs/plugins.md)")
            continue
        mod._name = path.name
        out.append(mod)
    return out


_PLUGINS = None


def plugins():
    """The plugin modules that loaded and match the API version, loaded on first use (after every page module)."""
    global _PLUGINS
    if _PLUGINS is None:
        _PLUGINS = load_plugins() if CFG.get("plugins") else []
    return _PLUGINS


def plugin_banner(name, msg):
    return box("warn", f"Plugin skipped: {name}", f"<p>{escape(msg)}. Its content is missing here until it's fixed.</p>")


def plugin_call(page_name, p, fn, *args):
    """Run one plugin function; on an exception, a warning box instead of its content (and the build goes on)."""
    from . import api
    try:
        return fn(*args, api)
    except Exception as e:  # noqa: BLE001
        msg = f"{fn.__name__} failed ({type(e).__name__}: {e})"
        PLUGIN_PROBLEMS.append((p._name, page_name, msg))
        return {"html": plugin_banner(p._name, msg)}


def slot(page_name, name):
    """Personal content at a named place: the insights for it, then what each plugin's SLOTS returns (docs/plugins.md)."""
    if name not in SLOT_NAMES[page_name]:
        SLOT_NAMES[page_name].append(name)
    out = []
    if name == "top":  # plugins that were skipped: say so on the pages they would have filled
        plugins()  # loaded, so _SKIPPED is complete
        out += [plugin_banner(n, msg) for n, pages, msg in _SKIPPED
                if (page_name in pages if pages is not None else page_name == "index.html")]
    out += [box(e.get("kind", "note"), e["title"], e["html"]) for e in INSIGHTS if e["page"] == page_name and e["slot"] == name]
    for p in plugins():
        fn = getattr(p, "SLOTS", {}).get((page_name, name))
        if fn:
            out.append(plugin_result(page_name, plugin_call(page_name, p, fn)))
    return "".join(out)


def plugin_result(page_name, r):
    """A plugin's answer: HTML, or a dict whose data / script go to the page's DATA and script; returns the HTML part."""
    if isinstance(r, dict):
        EXTRA[page_name]["data"].update(r.get("data") or {})
        if r.get("script"):
            EXTRA[page_name]["script"].append(r["script"])
        r = r.get("html", "")
    return r or ""


def plugin_routine(key, routine):
    """What a plugin's ROUTINES[key] (fn(routine, api)) returns for one strength routine, or {} without one:
    {"ex": rows, "after": HTML under the rows, "cards": [(title, HTML)] shown with the routine, "data", "script"}."""
    for p in plugins():
        fn = getattr(p, "ROUTINES", {}).get(key)
        if fn:
            r = plugin_call("plan.html", p, fn, routine)  # the routines are on plan.html → Gym
            return r if isinstance(r, dict) else {}
    return {}


ZONE_USES = ["easy", "aerobic", "tempo", "sub-threshold", "threshold+"]


def zone_range(z, i, n, sep="", lt="<"):
    """A zone's bpm range as text: '<156' for the first, '156–163' in between, '≥182' for the last."""
    return f"{lt}{sep}{z[1] + 1}" if i == 0 else f"≥{sep}{z[0]}" if i == n - 1 else f"{z[0]}–{z[1]}"


ZONE_DESCS = ["Easy / recovery: most running should be here", "Aerobic / steady", "Tempo / marathon effort",
              "Sub-threshold: half-marathon to threshold", "Threshold and above: 10K effort and faster"]


def zone_rows():
    """The Zone definitions table: the athlete's zones, the comparison set if any, and what each is for."""
    n = len(ZONES)
    return [[f"Z{i + 1}", zone_range(z, i, n, " ", "&lt;")] + ([zone_range(ZONES_COMPARE[i], i, n, " ", "&lt;")] if ZONES_COMPARE else [])
            + [ZONE_DESCS[i]] for i, z in enumerate(ZONES)]


ZONE_NAMES = [f"Z{i + 1} {zone_range(z, i, len(ZONES))} {ZONE_USES[i]}" for i, z in enumerate(ZONES)]
ZONE_COLOURS = [f"var(--z{i})" for i in range(1, 6)]
SERIES = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)"]
# Run types: fixed colours, matching the plan chips (easy s1, long s3, quality s2, race s4). Stack order validated for CVD
# (steady red next to easy/long is in the 6-8 floor band: OK with the bar gaps, legend and the definitions table).
RUN_TYPES = [("easy", "Easy", "var(--s1)"), ("steady", "Steady", "var(--s6)"), ("long", "Long", "var(--s3)"), ("tempo", "Tempo", "var(--s2)"),
             ("intervals", "Intervals", "var(--s5)"), ("race", "Race", "var(--s4)")]


# ── helpers ──────────────────────────────────────────────────────────────────

# Running seasons: 1 Sep → 31 Aug (summer break, then the new build and the autumn/spring races), labelled "2025/26".
# Every per-year analysis is built for both groupings; the header switch picks one (template.PERIOD_JS).
PERIODS = [("season", "season"), ("year", "year")]


def period_of(d: date, mode: str) -> str:
    if mode == "year":
        return str(d.year)
    y = d.year if d.month >= SEASON_START else d.year - 1
    return f"{y}/{(y + 1) % 100:02d}"


def period_start(key: str, mode: str) -> date:
    return date(int(key), 1, 1) if mode == "year" else date(int(key[:4]), SEASON_START, 1)


def period_keys(mode: str, since: date):
    """Periods that contain any run on or after `since`, oldest first."""
    return sorted({period_of(day(r), mode) for r in RUNS if day(r) >= since})


SPAN_WEEKS, SPAN_MONTHS = 8, 3  # the least a time chart spans, so a new athlete's first weeks aren't one bar in a wide empty axis


def axis_start(usual, first, end, weeks=0, months=0):
    """Where a time chart starts: its usual window's start (`usual`, None = no window), or the first day with data when the data
    starts later; but never less than `weeks` (Monday-aligned) or `months` (first of the month) before `end`, even when the
    usual window is shorter."""
    if months:
        floor = date(end.year, end.month, 1)
        for _ in range(months - 1):
            floor = date(floor.year - (floor.month == 1), (floor.month - 2) % 12 + 1, 1)
    else:
        floor = end - timedelta(days=end.weekday(), weeks=max(weeks - 1, 0))
    starts = [d for d in (usual, first) if d]
    return min(max(starts), floor) if starts else floor


def month_starts(start, end):
    """First day of each month from start's month to end's."""
    out, cur = [], date(start.year, start.month, 1)
    while cur <= end:
        out.append(cur)
        cur = date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
    return out


def month_label(m, months, quarters=False):
    """A month column's axis label: every month on a short axis (a year or less), else January's year (or each quarter)."""
    if len(months) <= 12:
        return m.strftime("%b") + (f" {m.strftime('%y')}" if m.month == 1 or m == months[0] else "")
    if quarters:
        return m.strftime("%b %y") if m.month in (1, 4, 7, 10) else ""
    return str(m.year) if m.month == 1 else ""


def by_period(fn, tag="div"):
    """HTML that depends on the season/year switch: fn(mode) once per grouping, all but the first hidden until picked."""
    return "".join(f'<{tag} data-period="{m}"{"" if i == 0 else " hidden"}>{fn(m)}</{tag}>' for i, (m, _) in enumerate(PERIODS))


def ms(d: str) -> int:
    """ISO date/datetime (local) → epoch ms, treating local time as UTC for plotting."""
    dt = datetime.fromisoformat(d[:19]) if "T" in d else datetime.fromisoformat(d)
    return int((dt - datetime(1970, 1, 1)).total_seconds() * 1000)


def day(r) -> date:
    return date.fromisoformat(r["start_local"][:10])


def pace(sec_per_km) -> str:
    """m:ss per displayed unit (km or mile, config.json → units); data is always seconds per km."""
    if sec_per_km is None:
        return "–"
    s = round(sec_per_km * KM_PER_UNIT) if IMPERIAL else round(sec_per_km)
    return f"{s // 60}:{s % 60:02d}"


def dist_txt(km, fmt="", unit=True) -> str:
    """A distance given in km, in the displayed unit: dist_txt(12.34, ".1f") → "12.3 km" (or "7.7 mi")."""
    v = km / KM_PER_UNIT if IMPERIAL and km is not None else km
    if IMPERIAL and v is not None and fmt in ("", "g"):  # whole km become long decimals in miles
        v, fmt = round(v, 1), "g"
    return f"{v:{fmt}}" + (f" {DIST_U}" if unit else "")


def elev_txt(m, fmt="", unit=True) -> str:
    """An elevation or climb given in metres, in the displayed unit (m or ft)."""
    v = m * FT_PER_M if IMPERIAL and m is not None else m
    return f"{v:{fmt}}" + (f" {ELEV_U}" if unit else "")


def wt_txt(kg, fmt="", unit=True) -> str:
    """A weight given in kg, in the displayed unit (kg or lb)."""
    v = kg * LB_PER_KG if IMPERIAL and kg is not None else kg
    return f"{v:{fmt}}" + (f" {WEIGHT_U}" if unit else "")


def dur(s) -> str:
    if s is None:
        return "–"
    s = round(s)
    h, m, x = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{x:02d}" if h else f"{m}:{x:02d}"


def parse_time(t: str):
    if not t:
        return None
    parts = [int(p) for p in t.split(":")]
    if len(parts) == 2:  # m:ss, or h:mm when it can't be minutes of a ≥ 21K race
        return parts[0] * 60 + parts[1]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def race_distance(label_km):
    return {21: 21.0975, 42: 42.195}.get(int(label_km) if label_km == int(label_km) else -1, label_km)


def table(headers, rows, num_cols=(), attrs=()):
    """`attrs`: each row's own attributes, as text ('data-x="1"')."""
    th = "".join(f'<th class="n">{escape(h)}</th>' if i in num_cols else f"<th>{escape(h)}</th>" for i, h in enumerate(headers))
    body = "".join((f"<tr {attrs[k]}>" if attrs else "<tr>") + "".join(f'<td class="n">{c}</td>' if i in num_cols else f"<td>{c}</td>" for i, c in enumerate(r)) + "</tr>" for k, r in enumerate(rows))
    return f'<div class="tablewrap"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def details(summary, inner):
    return f"<details><summary>{escape(summary)}</summary>{inner}</details>"


def box(kind, title, inner):
    return f'<div class="box {kind}"><div class="bt">{escape(title)}</div>{inner}</div>'


def card(cid, title, desc, extra=""):
    return f'<div class="card"><h3>{escape(title)}</h3><p class="desc">{desc}</p><div class="chart" id="{cid}"></div>{extra}</div>'


# Sources: every formula or threshold a page shows either cites one of these (checked by hand before adding, 2026-10-30)
# or is listed on the page as our own method / rule of thumb. key → (citation, link or None)
SOURCES = {
    "schoenfeld_load": ("Schoenfeld BJ, Grgic J, Ogborn D, Krieger JW. 2017. Strength and hypertrophy adaptations between low- vs. high-load "
                        "resistance training: a systematic review and meta-analysis. <i>J Strength Cond Res</i> 31(12):3508–3523.",
                        "https://pubmed.ncbi.nlm.nih.gov/28834797/"),
    "vispute": ("Vispute SS, Smith JD, LeCheminant JD, Hurley KS. 2011. The effect of abdominal exercise on abdominal fat. "
                "<i>J Strength Cond Res</i> 25(9):2559–2564.", "https://pubmed.ncbi.nlm.nih.gov/21804427/"),
    "prieske": ("Prieske O, Muehlbauer T, Granacher U. 2016. The role of trunk muscle strength for physical fitness and athletic performance "
                "in trained individuals: a systematic review and meta-analysis. <i>Sports Med</i> 46(3):401–419.",
                "https://doi.org/10.1007/s40279-015-0426-4"),
    "saeterbakken_climb": ("Saeterbakken AH et al. 2018. Effects of ten weeks dynamic or isometric "
                           "core training on climbing performance among highly trained climbers. <i>PLoS One</i>.",
                           "https://pmc.ncbi.nlm.nih.gov/articles/PMC6179192/"),
    "epley": ("Epley B. 1985. Poundage chart. <i>Boyd Epley Workout</i>, p. 86. Lincoln, NE: Body Enterprises.", None),
    "reynolds": ("Reynolds JM, Gordon TJ, Robergs RA. 2006. Prediction of one repetition maximum strength from multiple repetition "
                 "maximum testing and anthropometry. <i>J Strength Cond Res</i> 20(3):584–592.", "https://www.unm.edu/~rrobergs/478RMStrengthPrediction.pdf"),
    "zourdos": ("Zourdos MC et al. 2016. Novel resistance training-specific rating of perceived exertion scale measuring repetitions in reserve. "
                "<i>J Strength Cond Res</i> 30(1):267–275.", "https://doi.org/10.1519/JSC.0000000000001049"),
    "helms": ("Helms ER, Cronin J, Storey A, Zourdos MC. 2016. Application of the repetitions in reserve-based rating of perceived exertion "
              "scale for resistance training. <i>Strength Cond J</i> 38(4):42–49.", "https://ro.ecu.edu.au/ecuworkspost2013/2114"),
    "schoenfeld": ("Schoenfeld BJ et al. 2016. Longer interset rest periods enhance muscle strength and hypertrophy in resistance-trained men. "
                   "<i>J Strength Cond Res</i> 30(7):1805–1812.", "https://doi.org/10.1519/JSC.0000000000001272"),
    "morton": ("Morton RH, Fitz-Clarke JR, Banister EW. 1990. Modeling human performance in running. <i>J Appl Physiol</i> 69(3):1171–1177.",
               "https://doi.org/10.1152/jappl.1990.69.3.1171"),
    "karvonen": ("Karvonen MJ, Kentala E, Mustala O. 1957. The effects of training on heart rate; a longitudinal study. "
                 "<i>Ann Med Exp Biol Fenn</i> 35(3):307–315.", "https://pubmed.ncbi.nlm.nih.gov/13470504/"),
    "seiler": ("Seiler S. 2010. What is best practice for training intensity and duration distribution in endurance athletes? "
               "<i>Int J Sports Physiol Perform</i> 5(3):276–291.", "https://doi.org/10.1123/ijspp.5.3.276"),
    "friel_zones": ("Friel J. Joe Friel's quick guide to setting zones. TrainingPeaks.",
                    "https://www.trainingpeaks.com/learn/articles/joe-friel-s-quick-guide-to-setting-zones/"),
    "friel_drift": ("Friel J. Aerobic endurance and decoupling. TrainingPeaks.",
                    "https://www.trainingpeaks.com/learn/articles/aerobic-endurance-and-decoupling/"),
    "garmin_focus": ("Garmin. Training load focus (device manual; estimates by Firstbeat Analytics).",
                     "https://www8.garmin.com/manuals/webhelp/GUID-FFD1507E-4334-4F3A-A927-C80BA10A9918/EN-US/GUID-C3205D96-DAB6-4C93-A225-5B8D7B5A5621.html"),
    "riegel": ("Riegel PS. 1981. Athletic records and human endurance. <i>American Scientist</i> 69(3):285–290.", "https://www.jstor.org/stable/27850427"),
    "buchheit": ("Buchheit M. 2014. Monitoring training status with HR measures: do all roads lead to Rome? <i>Front Physiol</i> 5:73.",
                 "https://doi.org/10.3389/fphys.2014.00073"),
    "plews": ("Plews DJ, Laursen PB, Stanley J, Kilding AE, Buchheit M. 2013. Training adaptation and heart rate variability in elite endurance "
              "athletes: opening the door to effective monitoring. <i>Sports Med</i> 43(9):773–781.", None),
}
# per page: ([(what it's used for, [source keys])], [(own method or rule of thumb, how it was set)]); an entry may end with
# a section tag: it is left out while section(…, tag=) keeps that section off the page
PAGE_SOURCES = {
    "strength.html": (
        [("Estimated 1-rep max: kg × (1 + reps / 30)", ["epley"]),
         ("Estimates from many reps are less accurate; the study advises ≤ 10 reps, this page uses ≤ 12", ["reynolds"]),
         ("RPE and reps in reserve (RPE 10 = failure, 9 = 1 rep left…)", ["zourdos", "helms"]),
         ("2–3' of rest for heavy compound sets", ["schoenfeld"], "watch"),
         ("Load per gym session: heart-rate TRIMP, as on Load", ["morton"], "watch"),
         ("Core: muscle grows about the same from light to heavy loads (~6 to 30+ reps) when sets go near failure", ["schoenfeld_load"]),
         ("Core: ab exercises alone don't reduce belly fat, so visible abs depend mostly on body fat", ["vispute"]),
         ("Core training builds trunk strength a lot but transfers only modestly to performance; in climbers dynamic and isometric core work both helped",
          ["prieske", "saeterbakken_climb"])],
        [("Balance ratios (pull : push, posterior : quads, single-leg, calves and legs sets a week)", "rules of thumb for a runner who lifts, not lab norms"),
         ("Movement patterns, regions and session focus", "grouping by exercise name and the app's muscle groups (from the name when the app has none)"),
         ("Pairing watch sets with the app's sets, inferred sets", "own method, checked on the Jun–Oct 2026 sessions", "watch"),
         ("About 10–12 hard core sets a week; the exercise choice for running and climbing", "rule of thumb from the general volume research, not a core-specific study")]),
    "load.html": (
        [(f"Load: heart-rate TRIMP with exponential weighting ({TRIMP_A} · e<sup>{TRIMP_B} x</sup>, the usual form for {'women' if TRIMP_B < 1.9 else 'men'})", ["morton"]),
         ("Heart-rate reserve (x = share of the range from resting to max HR)", ["karvonen"]),
         ("Low aerobic / high aerobic / anaerobic split, the idea", ["garmin_focus"]),
         ("Most training easy (~80%)", ["seiler"]),
         ("Zones anchored on lactate threshold HR", ["friel_zones"]),
         ("LT1 check: drift under 5% on a steady hour", ["friel_drift"])],
        [(f"Bucket rules (HR ≤ {LT1}, {LT1}–{LTHR}, the pace rule for anaerobic)", f"own thresholds from your races and runs (Zones in {ATHLETE_FILE})"),
         ("Max HR, LTHR and LT1 (≈ 85% of LTHR)", "estimated from your own races; LT1 is the least certain"),
         *([("Scaling TRIMP to COROS units", "median COROS / TRIMP ratio over your own activities")] if MODULES.get("recovery") == "coros" else []),
         *[(f"Minutes played in {t['label'].lower()}", f"own method: HR ≥ {t['play_hr']} bpm on a 30 s median") for t in TEAM.values() if t["play_hr"]]]),
    "fitness.html": (
        [("Drift (aerobic decoupling) under 5% = aerobic endurance is sound", ["friel_drift"])],
        [(f"Pace at {REF_HR} bpm", f"own method: steady segments moved onto {REF_HR} bpm along your between-run HR/speed slope"),
         ("Heart rate at fixed paces", "own method, same slope; ±4.5% pace windows"),
         ("Recovery between reps", "own rule of thumb: HR drop 60 s after each rep while jogging; a 6+ bpm smaller drop on the last rep with a similar jog = fading")]),
    "races.html": (
        [("Endurance curve t₂ = t₁ · (d₂ / d₁)<sup>k</sup>; k = 1.06 is the usual value for running", ["riegel"], "endurance")],
        [("Your own exponent", "fitted to your best efforts", "endurance"),
         ("Typical marathon build-ups (50–70 km a week, several 28–32 km runs)", "common coaching practice, not a single study", "build-ups"),
         (f"{EFF_U.capitalize()} ({'1 mi per 528 ft' if IMPERIAL else '1 km per 100 m'} of climbing)"  # TRAIL_CLIMB_M in races.py
        , "a common trail rule of thumb; a personal factor could not be fitted yet", "trail"),
         (f"{EFF_U.capitalize()}/h at HR 170", f"own method: shifted along your between-run HR/speed slope, as pace at {REF_HR} bpm", "trail"),
         ("Race rating and the controlled-race time estimate", "own method; weights and thresholds set by hand (2026-11-15), explained under All races", "races")]),
    "recovery.html": (
        [("Resting HR as a daily monitoring tool, read against your own normal", ["buchheit"]),
         ("HRV read against your own baseline and its trend, not the absolute number", ["plews"])],
        [("HRV normal range and baseline", "$HRV_RANGE"),
         ("“5+ bpm over your average” on resting HR", "rule of thumb"),
         ("HR residual", "own method: steady-segment HR minus your $REF_YEARS HR-vs-speed line")]),
    "history.html": (
        [],
        [(f"Run types (easy = {EASY_SHARE:.0%}+ of the time ≤ {LT1} bpm, strides left out)", "the plan's own definition; rules in docs/metrics.md"),
         (f"Replace a shoe at {dist_txt(SHOE_LIMIT_KM)} (amber from {SHOE_WARN_KM})", "rule of thumb (running shoes are usually retired somewhere around 500–800 km)"),
         ("Climbing attempts from heart rate", "own method, thresholds chosen on 8 recordings (Nov 2025 – Sep 2026)", "attempts")]),
    "reviews.html": (
        [("Drift under 5%", ["friel_drift"])],
        [("Weekly score", "own: easy discipline 40, intensity 25, plan 35 (see Reading this page)"),
         (f"≤ {LT1} share and easy / borderline labels", "the plan's definition of easy")]),
}


def sources_html(filename):
    """The page's Sources section from PAGE_SOURCES ('' if none)."""
    if filename not in PAGE_SOURCES:
        return ""
    gone = HIDDEN[filename]
    refs, own = ([e[:2] for e in es if len(e) < 3 or e[2] not in gone] for es in PAGE_SOURCES[filename])
    if not refs and not own:
        return ""
    if filename == "recovery.html":  # texts that depend on the health data, known only after it is merged
        computed = any(d.get("hrv_range") == "computed" for d in HEALTH["days"])
        y = int(HEALTH["days"][0]["date"][:4]) - 1 if HEALTH["days"] else None
        fill = {"$HRV_RANGE": "own method: mean of your last 28 nights ± 1 SD (docs/metrics.md → Recovery)" if computed
                else f"{HEALTH_SRC}'s own, as the watch reports them",
                "$REF_YEARS": f"{y}–{(y + 1) % 100:02d}" if y else "usual"}
        own = [(what, fill.get(how, how).replace("$REF_YEARS", fill["$REF_YEARS"])) for what, how in own]
    def cite(k):
        text, url = SOURCES[k]
        return f'{text} <a href="{url}">link</a>' if url else text
    out = '<h2 id="sources">Sources</h2><div class="card">'
    if refs:
        out += '<h3>From the literature</h3><ul class="small">' + "".join(
            f'<li><b>{what}</b>: ' + "; ".join(cite(k) for k in keys) + "</li>" for what, keys in refs) + "</ul>"
    if own:
        out += ('<h3>Own methods and rules of thumb</h3><ul class="small">' + "".join(f"<li><b>{what}</b>: {how}.</li>" for what, how in own)
                + '</ul><p class="small">Definitions of the own methods are in docs/metrics.md.</p>')
    return out + "</div>"


# Sections that wait for data. A section with nothing to show yet isn't put on the page at all (so it has no entry in the
# page index either); when it will fill in by itself, a line in "Later on this page" (before Sources) says with what.
# Decided here, in Python: the charts' own "Nothing to show yet" (template.py) is only the fallback.
LATER = defaultdict(list)  # per page: [(section title, what brings it)]
HIDDEN = defaultdict(set)  # per page: tags of the sections left out (their PAGE_SOURCES entries go too)


def section(filename, html_, ready, title=None, when=None, tag=None):
    """html_ when ready; else '' and, given when ("with your first trail race"), a line for the page's "Later on this page"
    list; tag: that section's Sources entries are left out too. Call it before the page's sources_html()."""
    if ready:
        return html_
    if when:
        LATER[filename].append((title, when))
    if tag:
        HIDDEN[filename].add(tag)
    return ""


def later_html(filename):
    """The "Later on this page" block: one line per section waiting for data ('' if none). Folded past 8 lines."""
    items = LATER.pop(filename, [])
    if not items:
        return ""
    lis = '<ul class="small later">' + "".join(f"<li><b>{escape(t)}</b>: {w}.</li>" for t, w in items) + "</ul>"
    desc = '<p class="desc">These sections fill in by themselves once the data they need arrives.</p>'
    return ('<h2 id="later">Later on this page</h2><div class="card">' + desc
            + (details(f"{len(items)} sections", lis) if len(items) > 8 else lis) + "</div>")


_H2 = re.compile(r"<h2(\s[^>]*)?>(.*?)</h2>", re.S)
_SECTION_EDGE = re.compile(r"<h2[\s>]|<section[\s>]|</section>")


def section_key(attrs, h2_html):
    """The slot key of a section: "section:" + the heading's id, or else the anchor the page index gives it (TOC_JS:
    the text before any colon, slugged): "Heart rate at fixed paces" → "section:heart-rate-at-fixed-paces"."""
    m = re.search(r'\bid="([^"]+)"', attrs or "")
    if m:
        return "section:" + m.group(1)
    text = re.sub(r"<[^>]+>", "", h2_html).split(":")[0].replace("&amp;", "&").lower()
    return "section:" + re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def auto_slots(page_name, body):
    """Slots every page has without being placed by hand: "top" (under the title and its lede), one
    "section:<heading>" at the end of each h2 section, and "end" (before Sources). The body is unchanged unless an
    insight or a plugin fills one of them."""
    h1 = body.find("</h1>")
    top = h1 + 5 if h1 >= 0 else 0
    lede = re.match(r"\s*<p class=\"lede\".*?</p>", body[top:], re.S)
    if lede:
        top += lede.end()
    spots = [(top, "top")]
    for m in _H2.finditer(body):
        nxt = _SECTION_EDGE.search(body, m.end())
        spots.append((nxt.start() if nxt else len(body), section_key(m.group(1), m.group(2))))
    spots.append((len(body), "end"))
    filled = [(pos, i, html_) for i, (pos, name) in enumerate(spots) if (html_ := slot(page_name, name))]
    for pos, _, html_ in sorted(filled, reverse=True):  # from the end, so earlier positions stay valid; ties keep page order
        body = body[:pos] + html_ + body[pos:]
    return body


def page(filename, title, description, body, data, script, *args, sources=True, **kwargs):
    """template.page plus the automatic slots, "Later on this page" and the Sources section (sources=False: the page
    places sources_html itself, after later_html), and what plugins added."""
    body = auto_slots(filename, body)
    if sources:
        body += later_html(filename)
    extra = EXTRA[filename]
    if IMPERIAL:  # the engine's own pace labels; the athlete's texts ("4:35/km") are left as written
        body, script = body.replace("min/km", "min/mi"), script.replace("min/km", "min/mi").replace("title:'kg'", "title:'lb'")
    end = sources_html(filename) if sources else ""
    HIDDEN.pop(filename, None)
    return template.page(filename, title, description, body + end, {**data, **extra["data"]},
                         script + "".join(extra["script"]), *args, **kwargs)


# Heart rate can be missing from every run (no strap or watch that records it, or the history is still on its way), or
# from some. So each page asks for what it needs: load_events() for load, v150_points() for pace at the reference HR,
# the HR/speed slope for residuals. A page that has nothing at all to show puts no_hr_box() in its place.
HAS_STREAMS = any(r.get("stream") for r in RUNS)
HAS_HR = any(r.get("hr_med") for r in RUNS)
NO_HR_SHORT = ("your runs have no heart rate" if HAS_STREAMS else
               'needs heart rate: arrives with your history (<a href="guide.html">setup</a>)')


def no_hr_box():
    """Why a page has no heart rate to work with, and what brings it."""
    if HAS_STREAMS:
        return box("note", "Your runs have no heart rate",
                   "<p>This page is worked out from heart rate, and your runs have no heart rate in them. It fills in once you record some "
                   "with a chest strap or a watch that measures it. Distance, pace, races and the plan work without it.</p>")
    return box("note", "Waiting for your heart-rate data",
               "<p>This page needs the heart rate of your runs. It fills in at the next refresh after your history arrives: "
               "the Strava archive in <code>strava-export/</code>, or your watch's files in <code>activity-files/</code> "
               "(see <a href=\"guide.html\">the setup page</a>).</p>")


# Pages left out for this athlete: nothing to show, and nothing coming that a box could promise. Not built, not in the
# header nor the overview's links (template.LEFT_OUT, which already holds the pages of modules that are off). A page
# whose data is only on its way (the history not in yet, the first few runs) stays, with a box saying what fills it.
HR_SETTLED_RUNS = 8  # from this many runs with their detailed files and none with heart rate, the athlete runs without it
NO_HR_FOR_GOOD = len(RUNS) >= HR_SETTLED_RUNS and HAS_STREAMS and not HAS_HR
TEAM_HR = any(a.get("avg_hr") for a in OTHER if a["sport"] in TEAM)  # team sports with heart rate count in the load balance
LEFT_OUT_WHY = {page: why for page, why, out in (
    ("strength.html", "appears with your first gym session", not STRENGTH),
    ("reviews.html", "appears with your first plan, review or observation", not (PLAN["weeks"] or REVIEWS or OBS)),
    ("fitness.html", "appears with your first run with heart rate", NO_HR_FOR_GOOD),
    ("load.html", "appears with your first run with heart rate", NO_HR_FOR_GOOD and not TEAM_HR),
) if out and page not in template.LEFT_OUT}
template.LEFT_OUT |= set(LEFT_OUT_WHY)


def shown(filename):
    """Is this page built (and linked) for this athlete?"""
    return filename not in template.LEFT_OUT


def win_panes(group, panes, default=None):
    """One block per time window [(value, label, html)]; `default` (a value, else the first) is shown, the rest start hidden. Switched by win_toggle."""
    default = default or panes[0][0]
    return "".join(f'<div data-wg="{group}" data-win="{v}"{"" if v == default else " hidden"}>{h}</div>' for v, _, h in panes)


def win_toggle(group, panes, default=None):
    """JS for the window selector; it lands just before <div id="w-{group}">. Pass the same `default` as win_panes.
    One window: no selector."""
    if len(panes) < 2:
        return ""
    default = default or panes[0][0]
    return f"winToggle('{group}',{json.dumps([{'label': l, 'value': v, **({'on': True} if v == default else {})} for v, l, _ in panes], ensure_ascii=False)});\n"


def tiles(items):
    """(label, value, foot[, link]); the first three may hold HTML (e.g. by_period spans), without links when the tile is one."""
    tag = lambda url: (f'a class="tile" href="{url}"', "a") if url else ('div class="tile"', "div")
    out = "".join(f'<{tag(u)[0]}><div class="label">{l}</div><div class="value">{v}</div><div class="foot">{f}</div></{tag(u)[1]}>' for l, v, f, u in ((*x, None)[:4] for x in items))
    return f'<div class="grid tiles">{out}</div>'


def rolling_median(points, days=90, min_n=4):
    out = []
    for x, _ in points:
        win = [y for xx, y in points if abs(xx - x) <= days * 86400000 / 2]
        out.append((x, st.median(win) if len(win) >= min_n else None))
    return out


def breaks(min_days=21):
    ds = sorted({day(r) for r in RUNS})
    return [(a, b, (b - a).days) for a, b in zip(ds, ds[1:]) if (b - a).days >= min_days]


def weekly_km():
    wk = defaultdict(lambda: [0.0, 0])
    for r in RUNS:
        d = day(r)
        monday = d - timedelta(days=d.weekday())
        wk[monday][0] += (r.get("distance") or 0) / 1000
        wk[monday][1] += 1
    return wk


def km_in_window(end: date, weeks: int):
    start = end - timedelta(weeks=weeks)
    sel = [r for r in RUNS if start <= day(r) < end]
    return sel, sum((r.get("distance") or 0) for r in sel) / 1000


# ── health ───────────────────────────────────────────────────────────────────

HRV_WINDOW = 28  # nights in the computed HRV baseline and normal range (as COROS's own: see docs/metrics.md)
HRV_MIN_NIGHTS = 14  # fewer nights in the window: no baseline or range yet


def fill_hrv_range(days):
    """Baseline (mean of the last HRV_WINDOW nights) and normal range (baseline ± 1 SD of them) for days whose source
    gives none. Checked against COROS's own values over six months: within ~0.6 ms on average."""
    hrv_days = [d for d in days if d.get("hrv")]
    for i, d in enumerate(hrv_days):
        if d.get("hrv_lo") is not None or d.get("hrv_base") is not None:
            continue
        kind = d.get("hrv_kind", "rmssd")  # RMSSD and SDNN nights don't mix
        win = [x["hrv"] for x in hrv_days[max(0, i - HRV_WINDOW + 1):i + 1] if x.get("hrv_kind", "rmssd") == kind
               and date.fromisoformat(x["date"]) > date.fromisoformat(d["date"]) - timedelta(days=HRV_WINDOW)]
        if len(win) >= HRV_MIN_NIGHTS:
            m, sd = st.mean(win), st.stdev(win)
            d.update(hrv_base=round(m), hrv_lo=round(m - sd), hrv_hi=round(m + sd), hrv_range="computed")


def merge_health():
    """data/health.json from the daily snapshots: coros_<date>.json (COROS MCP) and wellness_<date>.json (any other
    source, e.g. intervals.icu; same day records). Later snapshots override earlier ones per day."""
    days, fitness, fetched, source = {}, None, None, None
    snaps = [s for s in (DATA / "snapshots").glob("coros_*.json") if not s.name.startswith(("coros_te_", "coros_other_"))]
    snaps += list((DATA / "snapshots").glob("wellness_*.json"))
    for snap in sorted(snaps, key=lambda s: (s.stem.rsplit("_", 1)[-1], s.name)):  # by date, then name
        doc = json.loads(snap.read_text())
        for d in doc["days"]:
            days.setdefault(d["date"], {}).update(d)
            if snap.name.startswith("wellness_"):
                days[d["date"]]["source"] = doc["source"]
            else:
                days[d["date"]].pop("source", None)
        fitness, fetched = doc.get("fitness", fitness), doc.get("fetched", fetched)
        source = doc.get("source", source)
    ordered = [days[k] for k in sorted(days)]
    fill_hrv_range(ordered)
    health = {"fetched": fetched, "fitness": fitness, "days": ordered}
    if source and not source.startswith("coros"):
        health["source"] = source
    (DATA / "health.json").write_text(json.dumps(health, separators=(",", ":")))
    return health


HEALTH = merge_health()
HEALTH_SRC = HEALTH.get("source") or "COROS"  # how the pages name the daily health source


# the last day with data: a run or a health pull; with neither, today
UPDATED = max([r["start_local"][:10] for r in RUNS] + [HEALTH["fetched"] or ""], default="") or date.today().isoformat()
TODAY = max(date.today(), date.fromisoformat(UPDATED))  # the real day: which week it is, countdowns


# ══ shared ═══════════════════════════════════════════════════════════════════

D_KM = {"5k": 5, "10k": 10, "hm": 21.0975, "m": 42.195}


def best_efforts():
    """Fastest best effort per distance over all runs: {key: (seconds, run)}."""
    best = {}
    for key in D_KM:
        cands = [(r["best"][key], r) for r in RUNS if r.get("best", {}).get(key)]
        if cands:
            best[key] = min(cands, key=lambda c: c[0])
    return best


def race_exponent(key, best=None):
    """Riegel-style exponent from the 10K best to `key`'s best (log time ratio / log distance ratio), or None without both."""
    best = best if best is not None else best_efforts()
    if "10k" not in best or key not in best:
        return None
    return math.log(best[key][0] / best["10k"][0]) / math.log(D_KM[key] / 10)


V150_TYPES = ("easy", "steady", "long")  # intervals/tempo only get steady pairs from jogs after hard reps, where HR is still high: too slow


def v150_points():
    """(ms, sec/km, run) of pace at the reference HR on easy, steady and long runs, from config.json → recent_from."""
    return [(ms(r["start_local"]), 1000 / r["v150"], r) for r in RUNS if r.get("v150") and r["type"] in V150_TYPES and 2.0 < r["v150"] < 5
            and r["start_local"] >= RECENT]


def v150_est_points():
    """Like v150_points(), for the runs without a value that have a long-section estimate (metrics.py → v150_estimate).
    Only for the switch on fitness.html: never in "now", the weekly values or the aim."""
    return [(ms(r["start_local"]), 1000 / r["v150_est"], r) for r in RUNS if r.get("v150_est") and not r.get("v150") and r["type"] in V150_TYPES
            and 2.0 < r["v150_est"] < 5 and r["start_local"] >= RECENT]


def v150_why(r) -> str:
    """Why a run has no pace at the reference HR, for tooltips; "" when it has one or the reason isn't known."""
    if r["type"] not in V150_TYPES:
        return "only easy, steady and long runs get one"
    if r.get("v150"):
        return ""
    if not r.get("hr_med"):
        return "no heart rate for this run"
    near = r.get("v150_min")
    if near is None or near >= V150_NEED_MIN:
        return ""
    steady = r.get("steady_n", 0) * 15 / 60
    why = f"only {near:g} min of steady running at {REF_HR - REF_BAND}–{REF_HR + REF_BAND} bpm, needs {V150_NEED_MIN}"
    if steady >= V150_NEED_MIN and r.get("steady_hr") and abs(r["steady_hr"] - REF_HR) > REF_BAND:
        return why + f" (its steady running was at about {r['steady_hr']:.0f} bpm)"
    return why + " (steady = flat, no stops, even pace for 2 min)"


def when_txt(d) -> str:
    """Tooltip date, e.g. "Thu 5 Nov 2026" (from a date or an ISO string)."""
    return (d if isinstance(d, date) else date.fromisoformat(str(d)[:10])).strftime("%a %-d %b %Y")


def run_sub(r) -> str:
    """Line under a run's name in chart tooltips: date · km · pace (the pace-at-reference-HR style, used by every per-run chart)."""
    km = (r.get("distance") or 0) / 1000
    parts = [when_txt(r["start_local"])]
    if km:
        parts.append(f"{dist_txt(km, ".1f")}")
        if r.get("moving_time"):
            parts.append(f"{pace(r['moving_time'] / km)}{PACE_U}")
    return " · ".join(parts)


def v150_point(x, y, r):
    """Chart point for pace at the reference HR; the tooltip shows the run name with its date, distance and pace underneath."""
    pt = {"x": x, "y": round(y), "title": r["name"], "sub": run_sub(r), "label": f"pace at {REF_HR} bpm"}
    if r.get("v150_rough"):
        pt["label"] = f"pace at {REF_HR} bpm, rough"
        pt["extra"] = [{"value": f'{r.get("v150_min", "?")} min', "label": f"steady near {REF_HR} bpm (10+ is reliable)"}]
    return pt


# "now" for pace at the reference HR (the overview line, tiles and reviews): median of the last 60 days' easy/long runs, at least
# V150_MIN; with only V150_ROUGH it is still shown, marked ≈ (one run's value is ±30 s/km, so a median of 3 is ±20 s)
V150_DAYS, V150_MIN, V150_ROUGH = 60, 4, 3


def v150_win(pts, d):
    return [y for _, y, r in pts if d - timedelta(days=V150_DAYS - 1) <= day(r) <= d]


def v150_at(pts, d):
    """Pace at 150 bpm "now" on day d: median of the runs in the 60 days up to and including d; None under V150_ROUGH runs."""
    win = v150_win(pts, d)
    return st.median(win) if len(win) >= V150_ROUGH else None


def v150_rough(monday):
    """True if a week's value (as of its Sunday) rests on fewer than V150_MIN runs."""
    return len(v150_win(v150_points(), date.fromisoformat(monday) + timedelta(days=6))) < V150_MIN


def v150_txt(monday, y):
    """A week's pace at the reference HR, with ≈ and a tooltip when it is rough."""
    return (f'<span class="rough" title="Rough: under {V150_MIN} easy runs in the {V150_DAYS} days">≈ {pace(y)}</span>'
            if v150_rough(monday) else pace(y))


def v150_weekly():
    """{Monday: sec/km} pace at the reference HR as the overview showed it at the end of each week (v150_at on its Sunday; rebuilt on
    2026-10-28 when the method changed to easy/long runs only). Kept in data/v150_weekly.json; a week is frozen once the data reaches the Monday after it, so later re-estimates
    of single runs don't rewrite what it was. Weeks not in the file yet are filled from the current runs."""
    f = DATA / "v150_weekly.json"
    doc = json.loads(f.read_text()) if f.exists() else {}
    pts = v150_points()
    upd = date.fromisoformat(UPDATED)
    if not pts:  # no runs with enough heart rate (yet): nothing to follow
        return doc
    w = date.fromisoformat(min(r["start_local"][:10] for _, _, r in pts))
    w -= timedelta(days=w.weekday())
    while w <= upd:
        end = w + timedelta(days=7)
        if w.isoformat() not in doc or end > upd:
            upto = min(end, upd + timedelta(days=1))  # the week in progress: up to today, as the overview line's last point
            now = v150_at(pts, upto - timedelta(days=1))
            doc[w.isoformat()] = round(now, 1) if now is not None else None
        w = end
    f.write_text(json.dumps(doc, indent=0))
    return doc


def v150_trailing():
    """[(ms, sec/km)] at each run: the 60-day median (v150_at) up to and including its day, as known that day; then one point on
    the data's last day, so the line ends on the tile's value (without a run it still moves, as old runs leave the window)."""
    pts = v150_points()
    line = [(x, round(y, 1)) for x, _, r in pts if (y := v150_at(pts, day(r))) is not None]  # rounded as v150_weekly(), so both read the same second
    upd = date.fromisoformat(UPDATED)
    if pts and max(day(r) for _, _, r in pts) < upd and (now := v150_at(pts, upd)) is not None:
        line.append((ms(UPDATED), round(now, 1)))
    return line


def v150_review(hist, weeks):
    """(value at the end of the last reviewed week in sec/km, change since the week before the first); either may be None.
    The change is taken between the paces as shown (whole seconds per displayed unit, as pace() rounds them), so it always
    matches the two paces on the page: 353.4 → 351.7 reads 5:53 → 5:52, −1 s, not the exact −1.7 rounded to −2."""
    now = hist.get(weeks[-1])
    prev = hist.get((date.fromisoformat(weeks[0]) - timedelta(days=7)).isoformat())
    shown_s = lambda y: round(y * KM_PER_UNIT) if IMPERIAL else round(y)
    return now, (shown_s(now) - shown_s(prev) if now is not None and prev is not None else None)


def v150_cls(y):
    """Same thresholds as the overview tile: at or under the aim (plan.json → aims.v150) is good; no aim, no colour."""
    if not V150_AIM:
        return ""
    return "good" if y <= V150_AIM else "warn" if y <= V150_WARN else "bad"


def v150_hlines():
    """The aim as a chart line (JS literal)."""
    return f"[{{y:{V150_AIM},text:'{V150_BY} aim {pace(V150_AIM)}'}}]" if V150_AIM else "[]"


def v150_delta(d):
    return "±0 s" if round(d) == 0 else f"{round(d):+d} s".replace("-", "−")


def v150_now(hist):
    """The newest week's value (the week in progress, recomputed at every build); None without a run that gives one, when
    the history kept in the file would be all there is."""
    return hist[max(hist)] if hist and v150_points() else None


# ══ plan.html ════════════════════════════════════════════════════════════════

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def fdate(d: str, year=False) -> str:
    return date.fromisoformat(d).strftime("%a %-d %b %Y" if year else "%a %-d %b")


def rich(t: str) -> str:
    """Escape text and turn **bold** into <b>; used for the long review notes."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(t))


def points(items, kind):
    """Went well / watch out: a short headline per item, a grey detail line under it and, when the item has `more`, a fold with the rest."""
    more = lambda x: f'<details class="more"><summary>more</summary>{rich(x["more"])}</details>' if x.get("more") else ""
    out = "".join(f'<li><span class="t">{escape(x["t"])}</span><span class="d">{escape(x["d"])}</span>{more(x)}</li>' if isinstance(x, dict)
                  else f'<li><span class="t">{escape(x)}</span></li>' for x in items)
    return f'<ul class="pts {kind}">{out}</ul>'


CLIMB_SEG, CLIMB_GRADE = 200, 0.04             # race HR caps "on climbs": 200 m stretches rising ≥ 4% count as climbing


def score_cls(sc, draft=False):
    return "" if draft else "good" if sc["score"] >= 80 else "warn" if sc["score"] >= 60 else "bad"


def parts_txt(sc):
    return " · ".join(f"{n} {p}/{w}" for n, p, w in sc["parts"])


def score_badge(sc, draft=False):
    """Small pill for the summary table; hover for the breakdown."""
    if not sc:
        return "–"
    tip = parts_txt(sc) + ("\n" + "\n".join(sc["notes"]) if sc["notes"] else "")
    return f'<span class="score st {score_cls(sc, draft)}" title="{escape(tip)}">{sc["score"]}{" so far" if draft else ""}</span>'
