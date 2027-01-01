"""run.html: one page for every run and race. The page itself is a shell; each run is a small script file in assets/runs/
(RUN("<id>", {html, s, …})), loaded when the page opens with #<run id> (a script, because pages opened as files can't
fetch). Goal races have a file under race-<date> from the day they're in races.json: the plan before, the result after."""

import bisect
import gzip
import json
import math
import re
import statistics as st
from datetime import date, timedelta
from html import escape

from config import CACHE_DIR, KM_PER_UNIT
from streets import KX, KY, area_of, areas, track_box
from .common import (DAYS, DIST_U, HEALTH, LT1, OBS, PACE_U, PHASES, PLAN, RACES_DOC, REF_HR, REVIEWS, ROOT, RUNS, RUNS_DOC,
                     TODAY, UPDATED, V150_TYPES, activity_url, day, dist_txt, dur, elev_txt, fdate, km_in_window, pace, page, parse_time,
                     race_distance, rich, run_link, shown, table, tiles)
from .races import official_kms, race_kms, race_rating, rating_badge, rating_html, scaled_kms, signed, split_col, splits_total

OUT, STREETS_OUT = ROOT / "assets" / "runs", ROOT / "assets" / "streets"
STEP_S, MAX_PTS = 10, 360     # chart points: every 10 s, fewer on long runs
MAX_ROUTE = 900               # points of the route on the map (recorded every 5 s)
SMOOTH_S, SMOOTH_REPS_S = 30, 15  # pace: averaged over ± this many seconds; less where the reps should show
HR_NEAR_S = 10                # a point takes the heart rate logged this close to it (older watches log it every few seconds)
STOPPED = 1.2                 # m/s: slower than this is a stop or a walk, left out of the pace line
SIMILAR = 6                   # runs in the "similar runs" table
EDITIONS_CHART = 3            # editions of a race drawn km by km
LEAD_WEEKS = 12               # a race's build-up
ROUGH_ALT = 1.5               # m: mean bend of the altitude every 100 m; above it the recording is GPS noise, not hills
GRADE_SHOWN = 3               # %: the hills column shows when a km's gradient changes its pace by at least this
CLIMB_GRADE, CLIMB_M = 0.02, 20  # the climb shaded in a race's charts: its steepest stretch over this grade, if it gains this much
OFFICIAL_GAP_S = 5            # a recording further than this from the official time has its kms fitted to it in "ahead or behind"
SAME_COURSE_M = 400           # an incomplete race is held against another edition while their km marks are this close
PRED_DAYS = 90                # a shorter race this many days before a longer one makes a pair for the prediction


def stream(i):
    f = CACHE_DIR / "streams" / f"{i}.json.gz"
    return json.load(gzip.open(f)) if f.exists() else None


def track(i):
    f = CACHE_DIR / "tracks" / f"{i}.json"
    tr = json.loads(f.read_text()) if f.exists() else None
    return tr if tr and len(tr["t"]) > 10 else None


def samples(i, km=None, end=None, smooth=SMOOTH_S):
    """[[distance (shown unit), pace s/km, HR, altitude m], …], or None without a detailed recording. `km`: a race's distance, which
    the GPS distance is scaled to, and `end`: its last second (a watch can go on past the finish), both as its km splits have them."""
    s = stream(i)
    if not s or not s.get("d"):
        return None
    pts = [(t, d, h, a) for t, d, h, a in zip(s["t"], s["d"], s.get("hr") or [None] * len(s["t"]), s.get("alt") or [None] * len(s["t"])) if d is not None and (not end or t <= end)]
    if len(pts) < 20 or pts[-1][1] < 200:
        return None
    k_ = km * 1000 / pts[-1][1] if km else 1
    t, d = [p[0] for p in pts], [p[1] * k_ for p in pts]
    beats = [(p[0], p[2]) for p in pts if p[2]]
    ht, out = [b[0] for b in beats], []

    def hr(x):
        j = bisect.bisect_left(ht, x)
        q = min(beats[max(0, j - 1):j + 1], key=lambda b: abs(b[0] - x), default=None)
        return q[1] if q and abs(q[0] - x) <= HR_NEAR_S else None

    for x in range(int(t[0]), int(t[-1]) + 1, max(STEP_S, math.ceil(t[-1] / MAX_PTS))):
        k = min(bisect.bisect_left(t, x), len(t) - 1)
        lo, hi = bisect.bisect_left(t, max(t[0], x - smooth)), min(bisect.bisect_right(t, x + smooth), len(t)) - 1
        v = (d[hi] - d[lo]) / (t[hi] - t[lo]) if t[hi] > t[lo] else 0
        out.append([round(d[k] / 1000 / KM_PER_UNIT, 2), round(1000 / v) if v > STOPPED else None, hr(x), round(pts[k][3]) if pts[k][3] is not None else None])
    return out


def route(i, s, km=None, end=None):
    """The map's line: [[x, y, distance], …], x, y = metres east / south of the start, so the file never holds coordinates."""
    tr, rec = track(i), stream(i)
    if not s or not tr:
        return None
    pts = [(t, d) for t, d in zip(rec["t"], rec["d"]) if d is not None and (not end or t <= end)]
    t, k_ = [p[0] for p in pts], km * 1000 / pts[-1][1] if km else 1
    la0, lo0 = tr["lat"][0], tr["lon"][0]
    kx, out = KX * math.cos(math.radians(la0)), []
    for x, la, lo in [q for q in zip(tr["t"], tr["lat"], tr["lon"]) if not end or q[0] <= end][::max(1, math.ceil(len(tr["t"]) / MAX_ROUTE))]:
        k = min(bisect.bisect_left(t, x), len(t) - 1)
        q = [round((lo - lo0) * kx), round((la0 - la) * KY), round(pts[k][1] * k_ / 1000 / KM_PER_UNIT, 2)]
        if not out or q[:2] != out[-1][:2]:
            out.append(q)
    return out if len(out) > 10 else None


AREAS = areas()


def streets(i):
    """{key, x, y}: the downloaded streets (build/streets.py) a race's map uses and where its start is on them; None without them."""
    b = track_box(i) if AREAS else None
    key = area_of(b, AREAS) if b else None
    if not key:
        return None
    (la0, lo0), tr = AREAS[key]["origin"], track(i)
    return {"key": key, "x": round((tr["lon"][0] - lo0) * KX * math.cos(math.radians(la0))), "y": round((la0 - tr["lat"][0]) * KY)}


def write_streets(used):
    """assets/streets/<area>.js for the areas in use, a script each (STREETS("<area>", {roads, names})), shared by the editions of a race."""
    for k in used:
        STREETS_OUT.mkdir(parents=True, exist_ok=True)
        f = STREETS_OUT / f"{k}.js"
        text = f"STREETS({json.dumps(k)},{json.dumps({x: AREAS[k][x] for x in ('roads', 'names', 'far') if x in AREAS[k]}, ensure_ascii=False, separators=(',', ':'))})\n"
        if not f.exists() or f.read_text() != text:
            f.write_text(text)
    for f in STREETS_OUT.glob("*.js"):
        if f.stem not in used:
            f.unlink()


# ── hills ────────────────────────────────────────────────────────────────────
def grade_cost(g):
    """% slower at the same effort on a gradient of g %, as Strava's grade-adjusted pace has it: about −6% at −2%, +11% at +3%."""
    g = max(-9, min(15, g))
    return 3.27 * g + 0.133 * g * g


def hills(rc, km):
    """(effect of the gradient on each km's pace in %, the climb as [from km, to km]); None for what isn't known. From the goal's
    `course` when the race has one (every edition but those on the runner's `own_course`), else from the recording's altitude."""
    c = {} if rc.get("own_course") else next((g["course"] for g in RACES_DOC["goals"] if g.get("course") and same_event(g, rc)), {})
    grade = c.get("grade") if c.get("grade") and len(c["grade"]) == int(km) else None
    if (grade and c.get("climb")) or rc["kind"] != "road":
        return grade, c.get("climb")
    s = stream(rc["id"]) or {}
    pts = [(d, a) for d, a in zip(s.get("d") or [], s.get("alt") or []) if d is not None and a is not None]
    if len(pts) < 100:
        return grade, c.get("climb")
    d, n = [p[0] for p in pts], int(km * 10)
    step = d[-1] / (km * 10)
    near = lambda x: pts[bisect.bisect_left(d, x - 50):bisect.bisect_right(d, x + 50)] or [pts[min(bisect.bisect_left(d, x), len(d) - 1)]]
    alt = [st.mean(a for _, a in near(k * step)) for k in range(n + 1)]
    if st.mean(abs(a - 2 * b + e) for a, b, e in zip(alt, alt[1:], alt[2:])) > ROUGH_ALT:
        return grade, c.get("climb")
    up = [b - a for a, b in zip(alt, alt[1:])]
    cost = [grade_cost(x / step * 100) for x in up]
    own = [st.mean(cost[k:k + 10]) for k in range(0, int(km) * 10, 10)]
    best = now = at = 0
    climb = None
    for k, x in enumerate(up):  # the stretch that gains the most over CLIMB_GRADE
        now += x - CLIMB_GRADE * step
        if now <= 0:
            now, at = 0, k + 1
        elif now > best:
            best, climb = now, [at, k + 1]
    climb = [climb[0] / 10, climb[1] / 10] if climb and alt[climb[1]] - alt[climb[0]] >= CLIMB_M else None
    return grade or (own if max(map(abs, own)) >= GRADE_SHOWN else None), c.get("climb") or climb


# ── races: the same event over the years ─────────────────────────────────────

def event_key(x):
    """A race's event, from `event` (races.json) or its name without distance, year, time, brackets and emoji."""
    n = x.get("event") or x.get("name") or x.get("race") or ""
    n = re.sub(r"^\s*\d+(?:[.,]\d+)?K\s+", "", n)
    n = re.sub(r"\([^)]*\)|\d+:\d\d(:\d\d)?|\b(19|20)\d\d\b", " ", n)
    return re.sub(r"[^\w]+", " ", n.lower()).strip()


def same_event(a, b):
    a, b = event_key(a), event_key(b)
    return bool(a and b) and (a == b or (min(len(a.split()), len(b.split())) >= 2 and (a.startswith(b + " ") or b.startswith(a + " "))))


def race_secs(rc):
    """A race's time in seconds: the official one, else the recording's (h:mm names of long races count as the recording)."""
    run = BY_ID.get(rc["id"], {})
    o = rc.get("official_time")
    if o and not ((rc.get("label_km") or 0) >= 21 and o.count(":") == 1):
        return parse_time(o)
    if partial(rc):
        return None
    return run.get("elapsed_time") or run.get("moving_time")


def partial(rc):
    """A race whose recording is well short of (or past) its distance: dropped out, or the watch stopped."""
    run = BY_ID.get(rc["id"], {})
    return bool(rc.get("label_km") and run.get("distance") and abs(run["distance"] / 1000 / race_distance(rc["label_km"]) - 1) > 0.05)


BY_ID = {r["id"]: r for r in RUNS}
RACE_BY_ID = {x["id"]: x for x in RACES_DOC["races"]}


def goal_of(rc):
    return next((g for g in RACES_DOC["goals"] if g["date"] == rc["date"]), None)


def editions(x, until=None):
    """Earlier (and this) editions of a race, newest first."""
    return sorted((r for r in RACES_DOC["races"] if same_event(r, x) and (not until or r["date"] <= until)), key=lambda r: r["date"], reverse=True)


def kms_of(rc):
    """A race's km splits, its GPS distance scaled to the official one; None when it can't be measured well."""
    return official_kms(BY_ID[rc["id"]], race_distance(rc["label_km"])) if rc.get("label_km") and rc["id"] in BY_ID else None


def short_kms(rc):
    """The whole kms of a race whose recording stops before its distance (dropped out, watch stopped), as the GPS measured them; None for
    the others. They can be held against the same kms of another edition."""
    s = stream(rc["id"]) if partial(rc) else None
    pts = [x for x in zip(s["t"], s["d"], s.get("hr") or [None] * len(s["t"])) if x[1] is not None] if s and s.get("d") else []
    if len(pts) < 20 or not 2000 <= pts[-1][1] < race_distance(rc["label_km"]) * 1000:
        return None
    return scaled_kms(*([x[i] for x in pts] for i in range(3)), pts[-1][1] / 1000)


def fitted(rc, ks):
    """A race's km times, scaled to the official time when the recording is further than OFFICIAL_GAP_S from it."""
    o, tot = parse_time(rc.get("official_time")), sum(k[0] for k in ks)
    f = o / tot if o and len(ks) == rc.get("label_km") and abs(o - tot) > OFFICIAL_GAP_S else 1
    return [k[0] * f for k in ks]


def edition_before(rc):
    """(the last complete edition before this one, its km splits), or (None, None)."""
    for e in editions(rc, rc["date"])[1:] if rc["kind"] == "road" and not rc.get("own_course") else []:
        if not e.get("own_course") and e.get("label_km") == rc.get("label_km") and not partial(e) and (k := kms_of(e)):
            return e, k
    return None, None


def same_kms(rc, e, n):
    """How many of the first n kms two editions ran on the same course: up to the first km mark further apart than SAME_COURSE_M."""
    at = []
    for x in (rc, e):
        rec, tr = stream(x["id"]), track(x["id"])
        if not rec or not tr:
            return n
        pts = [(t, d) for t, d in zip(rec["t"], rec["d"]) if d is not None]
        t, d = [p[0] for p in pts], [p[1] for p in pts]
        f = race_distance(x["label_km"]) * 1000 / d[-1] if not partial(x) else 1
        idx = [min(bisect.bisect_left(tr["t"], t[min(bisect.bisect_left(d, k * 1000 / f), len(t) - 1)]), len(tr["t"]) - 1) for k in range(1, n + 1)]
        at.append([(tr["lat"][i], tr["lon"][i]) for i in idx])
    far = lambda a, b: math.hypot((a[0] - b[0]) * KY, (a[1] - b[1]) * KX * math.cos(math.radians(a[0])))
    return next((k for k, (a, b) in enumerate(zip(*at)) if far(a, b) > SAME_COURSE_M), n)


def hr_end(s):
    """Where the heart rate stops, when that's well before the end of the recording (a strap or sensor that gave up); else None."""
    last = max((p[0] for p in s or [] if p[2]), default=None)
    return last if last and last < s[-1][0] * 0.95 else None


def halves(kms):
    """(first half, second half) seconds from whole-km splits, the middle km of an odd count split in two."""
    n, a = len(kms), [k[0] for k in kms]
    h = n // 2
    mid = a[h] / 2 if n % 2 else 0
    return sum(a[:h]) + mid, sum(a[h + n % 2:]) + mid


def editions_html(x, this=None, until=None):
    """(table of every edition, chart series of the latest with km splits)."""
    eds = editions(x, until)
    if len(eds) < 2 and not (eds and this is None):
        return "", []
    rows, series = [], []
    for i, rc in enumerate(eds):
        t = race_secs(rc)
        before = next((race_secs(p) for p in eds[i + 1:] if p.get("label_km") == rc.get("label_km") and race_secs(p)), None)
        ks = kms_of(rc)
        run = BY_ID.get(rc["id"], {})
        h = halves(ks) if ks and len(ks) >= 4 else None
        fade = (h[1] / h[0] - 1) * 100 if h else None
        name = f"{rc['date'][:4]}" if sum(e["date"][:4] == rc["date"][:4] for e in eds) == 1 else fdate(rc["date"], True)[4:]
        short = None if ks else short_kms(rc)
        change = f'<span class="{"up" if t <= before else "dn"}">{"−" if t <= before else "+"}{dur(abs(t - before))}</span>' if t and before else "first" if i == len(eds) - 1 else "–"
        if short and (ref := edition_before(rc))[0] and same_kms(rc, ref[0], len(short)):
            n = same_kms(rc, ref[0], len(short))
            gap = sum(k[0] for k in short[:n]) - sum(fitted(*ref)[:n])
            change = f'<span class="{"up" if gap <= 0 else "dn"}">{"−" if gap <= 0 else "+"}{dur(abs(gap))}</span> <span class="small">at km {n}</span>'
        rows.append([f"<b>{name}</b>" if rc["id"] == this else run_link(rc["id"], name),
                     f"<b>{dur(t)}</b>" + ("" if rc.get("official_time") else ' <span class="small">watch</span>') if t
                     else f'<span class="small">recorded {dist_txt(run["distance"] / 1000, ".1f")}</span>' if run.get("distance") else "–",
                     change,
                     f'{run["avg_hr"]:.0f}' if run.get("avg_hr") else "–", f"{fade:+.1f}%".replace("-", "−") if fade is not None else "–"])
        full = next((len(s["v"]) for s in series if not s.get("short")), None)  # an incomplete one is drawn as far as it goes
        if (ks or short) and len(series) < EDITIONS_CHART and not (ks and full and len(ks) != full):
            series.append({"name": f"{name} · {dur(t) if ks else dist_txt(run["distance"] / 1000, ".1f")}", "v": [round(k[0], 1) for k in ks or short],
                           "this": rc["id"] == this, **({} if ks else {"short": True})})
    return table(["Edition", "Time", "Change", "Avg HR", "2nd half vs 1st"], rows, num_cols=(1, 2, 3, 4)), series if len(series) > 1 else []


def best_line(rc):
    """"PR, 20 s under 49:55 (Autumn 10K)" or how far off the best before it; official road times at the same distance."""
    t = race_secs(rc)
    if not t or not rc.get("official_time") or not rc.get("label_km") or rc["kind"] != "road":
        return ""
    prior = [(race_secs(p), p) for p in RACES_DOC["races"] if p["date"] < rc["date"] and p["kind"] == "road" and p.get("label_km") == rc["label_km"]
             and p.get("official_time") and race_secs(p)]
    if not prior:
        return f"Your first {rc['label_km']:g}K with an official time"
    b, p = min(prior, key=lambda z: z[0])
    where = f"{dur(b)} ({run_link(p['id'], re.sub(r'^[\d.,]+K ', '', p['name']))})"
    return f"<b>Official PR</b>, {gap_txt(b - t)} under {where}" if t < b else f"{gap_txt(t - b)} off the best before it, {where}"


def gap_txt(s):
    return f"{round(s)} s" if s < 60 else dur(s)


# ── pieces every run has ─────────────────────────────────────────────────────

def chips(items):
    return '<div class="lks">' + "".join(f'<a class="lk" href="{h}"{" target=_blank rel=noopener" if h.startswith("http") else ""}>{t}</a>' for t, h in items if h) + "</div>"


def plan_week(d):
    m = (d - timedelta(days=d.weekday())).isoformat()
    return next((w for w in PLAN["weeks"] if w["start"] == m), None)


def review_of(d):
    m = (d - timedelta(days=d.weekday())).isoformat()
    return next((r for r in REVIEWS if m in r["weeks"]), None) if shown("reviews.html") else None


def obs_html(o, heading=True):
    pts = "".join(f"<dt>{escape(p['k'])}</dt><dd>" + (rich(p["v"]) if isinstance(p["v"], str) else "<ul>" + "".join(f"<li>{rich(x)}</li>" for x in p["v"]) + "</ul>") + "</dd>"
                  for p in o.get("points") or [])
    return ('<div class="card">' + (f'<h3>{escape(o.get("t") or o["tag"])}</h3>' if heading else "") + (f'<p>{rich(o["text"])}</p>' if o.get("text") else "")
            + (f'<dl class="ob">{pts}</dl>' if pts else "") + "</div>")


def source_chips(r, goal=None):
    d, url = day(r), activity_url(r["id"])
    w, rv = plan_week(d), review_of(d)
    return chips([("Strava ↗" if url and "strava" in url else "Activity ↗", url),
                  ("Course analysis", escape(goal["analysis"]) if goal and goal.get("analysis") else None),
                  (f"Review of {fdate(rv['date'])[4:]}" if rv else "", f"reviews.html#r-{rv['date']}" if rv else None),
                  ("The plan", "plan.html" if w and shown("plan.html") else None)])


def charts(s, xy, has_plan=False, climb=False, osm=False):
    """The map next to the charts there is data for; drawn by RUN_JS."""
    if not s:
        return '<p class="small">No detailed recording of this run, so no charts.</p>'
    hr, alt = any(p[2] for p in s), len({p[3] for p in s if p[3] is not None}) > 1
    modes = [("1", "Pace"), *([("2", "HR")] if hr else []), *([("3", "Elevation")] if alt else []), *([("4", "Vs plan")] if has_plan else [])]
    hr_to = hr_end(s)
    desc = " ".join(x for x in ("Dashed: the plan." if has_plan else "", "Shaded: the climb." if climb else "",
                                f"The heart rate was only recorded to {DIST_U} {hr_to:.1f}." if hr_to else "") if x)
    lines = (f'<div class="card"><h3>{"Pace, heart rate and elevation" if hr and alt else "Pace and heart rate" if hr else "Pace and elevation" if alt else "Pace"}</h3>'
             + (f'<p class="desc">{desc}</p>' if desc else "")
             + '<div class="chart" id="c-pace"></div>' + ('<div class="chart" id="c-hr"></div>' if hr else "") + ('<div class="chart" id="c-alt"></div>' if alt else "") + "</div>")
    if not xy:
        return lines
    seg = '<div class="seg" id="c-mode">' + "".join(f'<button type="button" data-m="{m}" aria-pressed="{"true" if m == "1" else "false"}">{t}</button>' for m, t in modes) + "</div>"
    return (f'<div class="duo"><div class="card mapc"><div class="mh"><h3>Route</h3>{seg}</div><p class="desc" id="c-key"></p><div id="c-map"></div>'
            f'<p class="small mapf"><span id="c-hint"></span>' + ('<a href="https://www.openstreetmap.org/copyright" target=_blank rel=noopener>© OpenStreetMap contributors</a>' if osm else "") + f"</p></div>{lines}</div>")


def pick_table(head_, rows, spans, num_cols=()):
    """A table whose rows are stretches of the run ([from, to] km each): choosing one shows it on the map and the charts."""
    out, parts = "", table(head_, rows, num_cols).replace("<table>", '<table class="pick">', 1).split("<tbody><tr>", 1)
    for i, x in enumerate(parts[1].split("</tr><tr>")):
        a, b = spans[i]
        out += f'{"</tr>" if i else "<tbody>"}<tr data-x="{a / KM_PER_UNIT:.2f},{b / KM_PER_UNIT:.2f}" tabindex="0">{x}'
    return parts[0] + out


def duo(left, right, cls=""):
    """Two columns on a wide screen; one alone takes the whole width."""
    return f'<div class="duo{cls}">{left}{right}</div>' if left and right else left + right


def stack(cards):
    cards = [c for c in cards if c]
    return f'<div class="stack">{"".join(cards)}</div>' if len(cards) > 1 else "".join(cards)


def zone_bar(r):
    z = r.get("zones") or []
    if not sum(z):
        return ""
    tot = sum(z)
    return ('<h3>Time in zones</h3><div class="zb">' + "".join(f'<i style="width:{v / tot:.1%};background:var(--z{i + 1})"></i>' for i, v in enumerate(z) if v / tot > 0.005) + "</div>"
            + '<p class="small">' + " · ".join(f"Z{i + 1} {v / tot:.0%}" for i, v in enumerate(z) if v / tot > 0.005) + "</p>")


def morning(d):
    x = next((h for h in HEALTH["days"] if h["date"] == d.isoformat()), None)
    if not x:
        return ""
    bits = ([f"HRV <b>{x['hrv']} ms</b>" + (f" (range {x['hrv_lo']}–{x['hrv_hi']})" if x.get("hrv_lo") is not None else "")] if x.get("hrv") else []) \
        + ([f"resting HR <b>{x['rhr']}</b>"] if x.get("rhr") else []) + ([f"sleep <b>{x['sleep_min'] / 60:.1f} h</b>"] if x.get("sleep_min") else [])
    return f'<h3>That morning</h3><p>{" · ".join(bits)}</p>' if bits else ""


def reps_of(r):
    """Indexes of the laps that were the session's reps (metrics.py → rep_hrr), or the clearly faster ones."""
    laps = r.get("laps") or []
    if r["type"] not in ("intervals", "tempo") or len(laps) < 3:
        return set()
    if r.get("rep_hrr"):
        return set(r["rep_hrr"]["main"])
    sp = [x[2] / x[1] if x[1] else 0 for x in laps]
    usual = st.median(sp)
    return {i for i, v in enumerate(sp) if v > usual * 1.1 and laps[i][1] >= 20}


def laps_html(r):
    laps, reps = r.get("laps") or [], reps_of(r)
    if len(laps) < 2:
        return ""
    rows, spans, at, n = [], [], 0, 0
    for i, (_, secs, m, avg, mx) in enumerate(laps):
        n += i in reps
        lab = f"<b>Rep {n}</b>" if i in reps else ("Warm-up" if i < min(reps) else "Cool-down" if i == len(laps) - 1 else "Recovery") if reps else str(i + 1)
        p = pace(secs / m * 1000) if m and m > 20 else "–"
        rows.append([lab, dist_txt(m / 1000, ".2f") if m else "–", dur(secs), f"<b>{p}</b>" if i in reps else p, avg or "–", mx or "–"])
        spans.append((at / 1000, (at + (m or 0)) / 1000))
        at += m or 0
    return f'<div class="card"><h3>Laps</h3>{pick_table(["Lap", "Distance", "Time", "Pace", "Avg HR", "Max HR"], rows, spans, (1, 2, 3, 4, 5))}</div>'


def splits_html(r, fold=False):
    sp = r.get("splits") or []
    if len(sp) < 3:
        return ""
    return km_card(["Km", "Pace", "Avg HR"], [[i + 1, pace(s), h or "–"] for i, (s, h) in enumerate(sp)], (1, 2), fold)


def km_card(head_, rows, num_cols, fold=False, foot=""):
    t = pick_table(head_, rows, [(i, i + 1) for i in range(len(rows))], num_cols) + (f'<p class="small">{foot}</p>' if foot else "")
    return f'<details class="card"><summary><b>Km by km</b></summary>{t}</details>' if fold else f'<div class="card"><h3>Km by km</h3>{t}</div>'


def similar_html(r):
    """The latest runs of the same type up to this one."""
    same = [x for x in RUNS if x["type"] == r["type"] and x["start_local"] <= r["start_local"] and x.get("distance")][-SIMILAR:][::-1]
    if len(same) < 2:
        return ""
    iv = any(x.get("rep_hrr") for x in same)
    last = (lambda x: f'−{x["rep_hrr"]["drop"]:.0f}' if x.get("rep_hrr") else "–") if iv else \
        (lambda x: f'{"≈ " if x.get("decoupling_rough") else ""}{x["decoupling"]:.1f}%'.replace("-", "−") if x.get("decoupling") is not None else "–")
    rows = [[f'<span class="rn"><span class="small">{fdate(x["start_local"][:10], True)}</span><br>{f"<b>{escape(x["name"])}</b>" if x is r else run_link(x["id"], x["name"])}</span>', dist_txt(x["distance"] / 1000, ".1f", False),
             pace(x["moving_time"] / x["distance"] * 1000) if x.get("moving_time") else "–", x.get("hr_med") or "–", last(x)] for x in same]
    return f'<div class="card"><h3>Next to similar runs</h3>{table(["Run", DIST_U, "Pace", "Median HR", "HR drop" if iv else "Drift"], rows, num_cols=(1, 2, 3, 4))}</div>'


def nav(r):
    i = RUNS.index(r)
    link = lambda x, t: f'<a href="run.html#{x["id"]}">{t}</a>'
    return ('<div class="pn">' + (link(RUNS[i - 1], f'← {escape(RUNS[i - 1]["name"])}') if i else "<span></span>")
            + (link(RUNS[i + 1], f'{escape(RUNS[i + 1]["name"])} →') if i + 1 < len(RUNS) else '<span class="small">latest run</span>') + "</div>")


def head(crumb, title, meta):
    return f'<p class="crumb">{crumb}</p><h1>{escape(title)}</h1><p class="lede">{" · ".join(escape(m) for m in meta if m)}</p>'


def meta_of(r):
    w = plan_week(day(r))
    shoe = next((s["name"] for s in RUNS_DOC.get("shoes") or [] if s["id"] == r.get("shoe")), None)
    return [day(r).strftime("%A %-d %B %Y"), r["start_local"][11:16], shoe, PHASES.get(w["phase"]).name if w else None]


# ── a training run ───────────────────────────────────────────────────────────

def planned_done(r, d, reps):
    """What the plan had that day next to what was run (only for the day's first matching run)."""
    w = plan_week(d)
    items = [x for x in (w or {}).get("days", {}).get(DAYS[d.weekday()], []) if x["t"] in ("easy", "long", "quality", "race")]
    if not items:
        return ""
    km = (r.get("distance") or 0) / 1000
    laps = r.get("laps") or []
    if reps:
        rp = [laps[i] for i in sorted(reps)]
        done = f'{len(rp)} reps at {", ".join(pace(x[1] / x[2] * 1000) for x in rp if x[2])}{PACE_U}, {dist_txt(km, ".1f")} in all'
    else:
        done = f'{dist_txt(km, ".1f")} in {dur(r.get("moving_time"))}' + (f', {r["easy_share"]:.0%} of it at {LT1} bpm or less' if r.get("easy_share") is not None and r["type"] in V150_TYPES else "")
    return f'<h3>Planned and done</h3><p><b>Plan:</b> {escape(" + ".join(x["txt"] for x in items))}</p><p><b>Done:</b> {escape(done)}.</p>'


def run_doc(r):
    d, km = day(r), (r.get("distance") or 0) / 1000
    reps, laps = reps_of(r), r.get("laps") or []
    s = samples(r["id"], smooth=SMOOTH_REPS_S if reps or r["type"] in ("intervals", "tempo") else SMOOTH_S)
    xy = route(r["id"], s)
    it = [("Distance", dist_txt(km, ".1f"), dur(r.get("moving_time")))]
    if reps and (rp := [laps[i] for i in sorted(reps) if laps[i][2]]):
        ps = [x[1] / x[2] * 1000 for x in rp]
        it.append(("Reps", f"{pace(st.median(ps))}", f"{len(rp)} reps, {pace(min(ps))} to {pace(max(ps))}" if pace(min(ps)) != pace(max(ps)) else f"{len(rp)} reps" if len(rp) > 1 else "1 rep"))
    elif km and r.get("moving_time"):
        it.append(("Pace", pace(r["moving_time"] / km), PACE_U.strip("/") and f"per {DIST_U}"))
    if r.get("hr_med"):
        it.append(("Median HR", r["hr_med"], f'max {r["max_hr"]:.0f}' if reps and r.get("max_hr") else f'{r["easy_share"]:.0%} of it ≤ {LT1}' if r.get("easy_share") is not None else ""))
    if r.get("rep_hrr"):
        it.append(("HR drop after reps", f'−{r["rep_hrr"]["drop"]:.0f}', "bpm in the first minute"))
    elif r.get("decoupling") is not None:
        it.append(("Drift", f'{"≈ " if r.get("decoupling_rough") else ""}{r["decoupling"]:.1f}%'.replace("-", "−"), "short run, rough" if r.get("decoupling_rough") else "under 5% = aerobic"))
    if r.get("v150") and r["type"] in V150_TYPES:
        it.append((f"Pace at {REF_HR} bpm", ("≈ " if r.get("v150_rough") else "") + pace(1000 / r["v150"]), "rough" if r.get("v150_rough") else ""))
    c = r.get("coros") or {}
    if c.get("load") or r.get("load"):
        it.append(("Load", f'{c.get("load") or r["load"]:.0f}', f'watch · {c["focus"]}' if c.get("load") and c.get("focus") else "watch" if c.get("load") else ""))
    if r.get("elevation_gain"):
        it.append(("Climb", elev_txt(r["elevation_gain"], ".0f"), ""))
    side = [f'<div class="card">{h}</div>' for h in (planned_done(r, d, reps), morning(d) + zone_bar(r)) if h]
    obs = [obs_html(o) for o in OBS if o["date"] == d.isoformat()]
    lap, sp = laps_html(r) if reps else "", splits_html(r, fold=bool(reps))
    html = (head(f'<a href="history.html">History</a> › {TYPE_NAME.get(r["type"], r["type"].capitalize())}', r["name"], meta_of(r)) + source_chips(r) + tiles(it)
            + duo(side[0] if side else "", side[1] if len(side) > 1 else "") + charts(s, xy)
            + duo(stack([lap, sp]), stack([*obs, similar_html(r)])) + nav(r))
    doc = {"title": r["name"], "html": html, "s": s, "r": xy}
    if reps:  # shade the reps (laps give metres)
        at, doc["bands"], n = 0, [], 0
        for i, x in enumerate(laps):
            if i in reps:
                n += 1
                doc["bands"].append([round(at / 1000 / KM_PER_UNIT, 2), round((at + x[2]) / 1000 / KM_PER_UNIT, 2), str(n)])
            at += x[2] or 0
    return doc


TYPE_NAME = {"easy": "Easy runs", "steady": "Steady runs", "long": "Long runs", "intervals": "Intervals", "tempo": "Tempo", "race": "Races"}


# ── a race ───────────────────────────────────────────────────────────────────

def km_table(g, rc, ks, grade, rt, scaled=True):
    """(the race km by km, next to its plan when it has one; the plan and its HR caps as chart lines). `grade`: the gradient's
    effect per km, `rt`: the rating, for what each km cost."""
    sp = (g or {}).get("splits")
    col = split_col(g) if sp else None
    hcol = sp["head"].index("HR") if sp and "HR" in sp["head"] else None
    allow, cost = (sp or {}).get("allowance") or {}, {k["km"]: k for k in (rt or {}).get("kms", [])}
    got = ks or (race_kms(BY_ID[rc["id"]], g.get("distance_km")) if sp else [])
    rows, pl, cap = [], [], []
    for i, (t, hr) in enumerate(got):
        row = sp["rows"][i] if sp and i < len(sp["rows"]) else None
        p = parse_time(row[col]) if row and re.fullmatch(r"\d+:\d\d", row[col]) else None
        ran = pace(t) if KM_PER_UNIT == 1 else dur(t)
        cells = [i + 1]
        if sp:
            diff = round(t) - p if p else None
            cells += [row[col] if p else "–", f"<b>{ran}</b>", f'<span class="{"up" if diff <= 0 else "dn"}">{signed(diff)}</span>' if p else "–"]
        else:
            cells.append(f"<b>{ran}</b>")
        if grade:
            flat = t / (1 + grade[i] / 100) if i < len(grade) else None
            cells.append((pace(flat) if KM_PER_UNIT == 1 else dur(flat)) if flat else "–")
        m = re.match(r"≤ (\d+)", row[hcol]) if row and hcol is not None else None
        cells.append(f'{hr or "–"}' + (f' <span class="small">{escape(row[hcol]) if m else "no cap"}</span>' if row and hcol is not None else ""))
        if cost:
            c = cost.get(i + 1)
            why = escape((c or {}).get("why") or "", quote=True)
            cells.append("" if not c else f'<span class="small" title="{escape(allow.get(str(i + 1)) or "", quote=True)}">free</span>' if c["free"] and c["cost"] < 0.05
                         else f'<b class="dn" title="{why}">−{c["cost"]:.1f}</b>' if c["cost"] >= 0.05 else "")
        rows.append(cells)
        if p:
            x0, x1 = round((i + 0.02) / KM_PER_UNIT, 2), round((i + 0.98) / KM_PER_UNIT, 2)
            pl += [[x0, p], [x1, p]]
            if m:
                cap += [[x0, int(m.group(1))], [x1, int(m.group(1))]]
    if not rows:
        return "", [], []
    name = sp["head"][col] if sp else ""
    heads = ["Km", *([f"Plan {name}" if len(name) == 1 else "Plan", "Run", "±"] if sp else ["Time"]), *(["No hills"] if grade else []), "HR", *(["Points"] if cost else [])]
    foot = " ".join(x for x in ("The GPS distance is scaled to the official one, so the kilometres line up with the signs." if ks and scaled else "These are the watch's kilometres: with part of the race there's no official distance to scale them to." if ks else "",
                                "No hills: the pace with the gradient taken out." if grade else "",
                                "Points: what the km cost in the rating." if cost else "") if x)
    return km_card(heads, rows, tuple(range(1, len(heads))), fold=not sp and len(rows) > 25, foot=foot), pl, cap


def ahead(g, rc, ks):
    """Seconds ahead (+) or behind at each km: against the plan, and against the edition before (fitted to the official times)."""
    me, out = fitted(rc, ks), []
    run_sum = lambda ref: [0] + [round(sum(ref[:k]) - sum(me[:k]), 1) for k in range(1, min(len(me), len(ref)) + 1)]
    sp = (g or {}).get("splits")
    if sp:
        col = split_col(g)
        plan = [parse_time(x[col]) if re.fullmatch(r"\d+:\d\d", x[col]) else None for x in sp["rows"]][:len(me)]
        if len(plan) == len(me) and all(plan):
            out.append({"name": f"vs plan {sp['head'][col]}" if len(sp["head"][col]) == 1 else "vs the plan", "v": run_sum(plan)})
    e, k = edition_before(rc)
    if e and len(k) >= len(ks):
        ref, n = fitted(e, k), same_kms(rc, e, len(ks)) if partial(rc) else len(ks)
        if n:
            out.append({"name": f"vs {e['date'][:4]}", "v": run_sum(ref)[:n + 1], "fit": ref != [x[0] for x in k], **({"to": n} if n < len(ks) else {})})
    return out


def lead_up(d):
    """The weeks before a race: volume, longest run and the checkpoints noted in the observations."""
    sel, km = km_in_window(d, LEAD_WEEKS)
    if not sel:
        return ""
    longest = max(sel, key=lambda r: r.get("distance") or 0)
    out = (f'<p>{LEAD_WEEKS} weeks before: <b>{dist_txt(km / LEAD_WEEKS, ".0f")} a week</b>, {len(sel)} runs, the longest '
           f'{run_link(longest["id"], longest["name"])} ({dist_txt(longest["distance"] / 1000, ".1f")}, {fdate(longest["start_local"][:10])}).</p>')
    lo = (d - timedelta(weeks=LEAD_WEEKS)).isoformat()
    checks = [o for o in OBS if lo <= o["date"] < d.isoformat() and re.search(r"checkpoint|time trial", o.get("t") or "", re.I)][::-1]
    if checks:
        on = lambda o: next((r for r in RUNS if r["start_local"][:10] == o["date"]), None)
        out += table(["Date", "Session", "What it said"], [[fdate(o["date"]), run_link(on(o)["id"], on(o)["name"]) if on(o) else "–", escape(o["t"])] for o in checks])
    return f'<div class="card"><h3>The road here</h3>{out}</div>'


def plan_fold(g, open_=False):
    if not g or not g.get("plan"):
        return ""
    sp = g.get("splits")
    inner = f"<p>{rich(g['plan'])}</p>" + (table(sp["head"], [[escape(c) for c in r] for r in sp["rows"]] + [splits_total(sp)], num_cols=tuple(range(1, len(sp["head"]) - 1))) if sp else "")
    return f'<h2>Race plan</h2><div class="card">{inner}</div>' if open_ else f'<details class="card"><summary><b>The race plan</b> <span class="small">as it was on race day</span></summary>{inner}</details>'


def brief_html(ob):
    """The race in a few lines (observations.json → brief), its full notes folded below; the notes alone without them."""
    b = ob.get("brief")
    if not b:
        return obs_html(ob)
    full = obs_html(ob, heading=False)
    return ('<div class="card key">' + "".join(f'<div><b class="{c}">{t}</b><p>{rich(b[k])}</p></div>' for k, t, c in
            (("worked", "What worked", "g"), ("cost", "What cost time", "w"), ("next", "Next time", "n")) if b.get(k))
            + f'<details><summary>{escape(ob["t"])}: the full notes</summary>{full[len('<div class="card">'):-len("</div>")]}</details></div>')


def race_doc(r, rc):
    d, g = day(r), goal_of(rc)
    t, rt = race_secs(rc) or r.get("elapsed_time") or r.get("moving_time"), race_rating(rc)
    dist = race_distance(rc["label_km"]) if rc.get("label_km") else (r.get("distance") or 0) / 1000
    if r.get("distance") and abs(r["distance"] / 1000 - dist) / dist > 0.08:  # a partial recording or a mislabelled race, as on races.html
        dist = r["distance"] / 1000
    wins = [best_line(rc)]
    if g and g.get("target"):
        wins.append(f'Target {escape(g["target"])}')
    if rt:
        wins.append(f"Rating {rating_badge(rt, link=False)}")
    ks = kms_of(rc)
    km = race_distance(rc["label_km"]) if ks else None
    short = None if ks else short_kms(rc)
    if short:
        wins.append(f'Not the whole race: {dist_txt(r["distance"] / 1000, ".1f")} of {dist_txt(race_distance(rc["label_km"]), ".1f")} recorded')
    end = r.get("elapsed_time") if ks else None
    s = samples(r["id"], km, end)
    xy, (grade, climb) = route(r["id"], s, km, end), hills(rc, km) if ks else (None, None)
    it = [("Pace", pace(t / dist) if t and dist else "–", "official time" if rc.get("official_time") else "watch time")]
    if ks and len(ks) >= 4:
        a, b = halves(ks)
        said = lambda x: f'{abs(x - 1):.1%} {"slower" if x > 1 else "faster"}'
        foot = f"second half {said(b / a)}" + ("" if grade else ", hills included")
        if grade:
            fa, fb = halves([[k[0] / (1 + e / 100)] for k, e in zip(ks, grade)])
            foot += f"; <b>{said(fb / fa)}</b> without the hills"
        it.append(("Halves", f"{dur(a)} / {dur(b)}", foot))
    if r.get("avg_hr"):
        it.append(("Heart rate", f'{r["avg_hr"]:.0f}', (f'average, max {r["max_hr"]:.0f}' if r.get("max_hr") else "average") + (f", recorded to {DIST_U} {h:.1f}" if (h := hr_end(s)) else "")))
    if r.get("elevation_gain"):
        it.append(("Climb", elev_txt(r["elevation_gain"], ".0f"), ""))
    c = r.get("coros") or {}
    if c.get("load") or r.get("load"):
        it.append(("Load", f'{c.get("load") or r["load"]:.0f}', "watch" if c.get("load") else ""))
    html = (head('<a href="races.html">Races</a>', rc["name"], meta_of(r))
            + f'<div class="hero"><div class="big">{dur(t)}</div><div class="win">{"<br>".join(w for w in wins if w)}</div></div>' + source_chips(r, g) + tiles(it))
    ob = [o for o in OBS if o["date"] == rc["date"]]
    html += "".join(brief_html(o) for o in ob)
    tb, pl, cap = km_table(g, rc, ks or short, grade, rt, scaled=not short)
    osm = streets(r["id"]) if xy else None
    html += "<h2>The race</h2>" + charts(s, xy, bool(pl), bool(climb), bool(osm))
    gap = ahead(g, rc, ks or short) if ks or short else []
    lost = [k["km"] for k in rt["kms"] if k["cost"] >= 1] if rt else []
    m = morning(d) + zone_bar(r)
    before = [lead_up(d), f'<div class="card">{m}</div>' if m else ""]
    side = stack([
        '<div class="card"><h3>Ahead or behind</h3><p class="desc">Seconds at each km' + (f", {gap[0]['name']}" if len(gap) == 1 else "") + '. Up is ahead.' + (' Earlier times are fitted to the official one.' if any(x.get('fit') for x in gap) else '') + next((f" Up to km {x['to']}, where the two routes part." for x in gap if x.get('to')), '') + '</p><div class="chart" id="c-gap"></div></div>' if gap else "",
        f'<div class="card">{rating_html(rt, link=False, kms=not (tb and lost))}</div>' if rt else ""])
    if not side:  # nothing to hold it against: what came before goes next to the kms
        side, before = stack(before), []
    html += duo(tb or splits_html(r), side, " w")
    eds, series = editions_html(rc, rc["id"])
    html += editions_section(eds, series)
    before = (duo(*before) if before else "") + plan_fold(g)
    html += (f"<h2>Before the race</h2>{before}" if before else "") + nav(r)
    return {"title": rc["name"], "html": html, "s": s, "r": xy, "osm": osm, "plan": pl, "cap": cap, "gap": gap, "ed": series,
            "climb": [round(x / KM_PER_UNIT, 2) for x in climb] if climb else None}


def editions_section(tb, series):
    if not tb:
        return ""
    return "<h2>Every edition</h2>" + duo(f'<div class="card"><h3>Times</h3>{tb}</div>',
                                          '<div class="card"><h3>Km by km</h3><p class="desc">Up is faster.</p><div class="chart" id="c-ed"></div></div>' if series else "")


def predictions(g):
    """What the target can be held against: the watch's prediction, and your own ratio between a shorter race and this distance."""
    km, rows = g.get("distance_km"), []
    if not km:
        return rows
    key = next((k for x, k in ((5, "pred_5k"), (10, "pred_10k"), (21.0975, "pred_hm"), (42.195, "pred_m")) if abs(km - x) / x < 0.01), None)
    road = [x for x in RACES_DOC["races"] if x["kind"] == "road" and x.get("use_in_model") and x.get("official_time") and x.get("label_km") and race_secs(x)]
    dist = lambda x: race_distance(x["label_km"])
    cut = (date.fromisoformat(g["date"]) - timedelta(days=PRED_DAYS)).isoformat()
    now = max((x for x in road if cut <= x["date"] < g["date"] and dist(x) < km * 0.95), key=lambda x: (dist(x), x["date"]), default=None)
    if now:
        for long_ in sorted((x for x in road if abs(dist(x) - km) / km < 0.02), key=lambda x: x["date"], reverse=True):
            lo = (date.fromisoformat(long_["date"]) - timedelta(days=PRED_DAYS)).isoformat()
            pair = min((x for x in road if lo <= x["date"] < long_["date"] and x["label_km"] == now["label_km"]), key=race_secs, default=None)
            if pair:
                t = race_secs(now) * race_secs(long_) / race_secs(pair)
                rows.append([f'<span class="rn">{run_link(now["id"], now["name"])}, with the ratio of {run_link(pair["id"], pair["name"])} → {run_link(long_["id"], long_["name"])}</span>', f"<b>{dur(t)}</b>"])
    p = (HEALTH["fitness"] or {}).get(key) if key else None
    return rows + ([["Your watch's prediction", f"<b>{escape(p)}</b>"]] if p else [])


def goal_doc(g):
    """A goal race that hasn't been run: the target, the plan, what points to it, the weeks left and past editions."""
    d = date.fromisoformat(g["date"])
    eds = editions(g, g["date"])
    best = min((e for e in eds if race_secs(e) and e.get("official_time")), key=race_secs, default=None)
    wins = [f'<b>Target {escape(g["target"])}</b>' if g.get("target") else "", f'Your best here: {dur(race_secs(best))} ({run_link(best["id"], best["date"][:4])})' if best else "",
            escape(g["status"]) if g.get("status") not in (None, "planned") else ""]
    html = (head('<a href="races.html">Races</a>', g["race"], [d.strftime("%A %-d %B %Y"), g.get("start"), dist_txt(round(g["distance_km"], 1), ".3g") if g.get("distance_km") else None])
            + f'<div class="hero"><div class="big" data-until="{g["date"]}">{d.strftime("%-d %b")}</div><div class="win">{"<br>".join(w for w in wins if w)}</div></div>'
            + chips([("Course analysis", escape(g["analysis"]) if g.get("analysis") else None), ("The plan", "plan.html" if shown("plan.html") else None)])
            + (f'<p>{rich(g["summary"])}</p>' if g.get("summary") else "") + plan_fold(g, True))
    if pr := predictions(g):
        html += f'<h2>What points to it</h2><div class="card">{table(["From", "Predicts"], pr, num_cols=(1,))}</div>'
    now = (TODAY - timedelta(days=TODAY.weekday())).isoformat()
    ws = [w for w in PLAN["weeks"] if now <= w["start"] <= g["date"]]
    if ws:
        key = lambda w: next((x["txt"] for dd in DAYS for x in w["days"].get(dd, []) if x["t"] == "quality"), "–")
        html += '<h2>The road there</h2><div class="card">' + table(["Week", DIST_U, "Longest run", "Key session"], [
            [fdate(w["start"])[4:] + (f' <span class="pill">{escape(w["tag"])}</span>' if w.get("tag") else ""), dist_txt(w["km"], ".0f", False), dist_txt(w["long_km"], "g") if w.get("long_km") else "–", escape(key(w))] for w in ws], num_cols=(1, 2)) + "</div>"
    tb, series = editions_html(g, None, g["date"])
    return {"title": g["race"], "html": html + editions_section(tb, series), "ed": series}


# ── the page and its data files ──────────────────────────────────────────────

RUN_JS = r"""
const CUR={id:null};
function RUN(id,o){if(id!==CUR.id)return;const a=$('#run');
  if(typeof o==='string'){CUR.id=o;load(o);return}  // a goal race that's been run: its run's page
  a.innerHTML=o.html;document.title=o.title;
  a.querySelectorAll('a[href^="run.html#"]').forEach(x=>x.setAttribute('href',x.getAttribute('href').slice(8)));  // stays on this page: Obsidian doesn't reopen the file it shows
  const u=a.querySelector('[data-until]');if(u){const [y,m,d]=u.dataset.until.split('-').map(Number),t=new Date(),n=Math.round((new Date(y,m-1,d)-new Date(t.getFullYear(),t.getMonth(),t.getDate()))/864e5);
    if(n>=0)u.textContent=n===0?'Today':n+(n===1?' day':' days')}
  const S=o.s;if(S){const T=i=>({title:S[i][0].toFixed(1)+' '+DATA.unit}),bands=(o.bands||[]).map(b=>({x0:b[0],x1:b[1],text:b[2]})).concat(o.climb?[{x0:o.climb[0],x1:o.climb[1]}]:[]),x={type:'num',fmt:'num',min:0,max:endOf(S)};
    const line=(k,n,c)=>({name:n,color:c,points:S.map((p,i)=>({x:p[0],y:p[k],...T(i)}))}),dash=(n,v)=>v&&v.length?[{name:n,color:'var(--ink-3)',width:1.5,dash:'5 4',noTip:true,points:v.map(p=>({x:p[0],y:p[1]}))}]:[];
    // a few very slow seconds (a start, a stop) would flatten the rest: the axis ends a bit past the slowest 3%; the same for heart rate before it has risen
    const nth=(k,f)=>{const v=S.map(p=>p[k]).filter(v=>v).sort((a,b)=>a-b);return v[Math.floor(v.length*f)]},slow=nth(1,.97)*1.06,low=nth(2,.03)-4;
    const pl=line(1,'Pace','var(--s1)');pl.points.forEach(p=>{if(p.y>slow)p.y=null});pl.gap=x.max/12;const hr=line(2,'Heart rate','var(--s2)');hr.points.forEach(p=>{if(p.y<low)p.y=null});
    lineChart($('#c-pace'),{height:215,x,y:{fmt:'pace',invert:true},bands,crosshair:true,series:[pl,...dash('Plan',o.plan)]});
    lineChart($('#c-hr'),{height:185,x,y:{fmt:'bpm'},bands,crosshair:true,hlines:o.cap&&o.cap.length?[]:[{y:DATA.lt1,text:'LT1 '+DATA.lt1}],series:[hr,...dash('HR cap',o.cap)]});
    lineChart($('#c-alt'),{height:120,x,y:{fmt:'int',n:2},bands:bands.map(b=>({...b,text:''})),crosshair:true,series:[line(3,'Elevation (m)','var(--ink-3)')]});
    follow(o,o.r&&$('#c-map')?routeMap($('#c-map'),o):null)}
  const ahead=v=>(v>0?'+':v<0?'−':'')+Math.abs(Math.round(v))+' s',C=['var(--s1)','var(--s4)','var(--s3)'];FMT.ahead=ahead;
  if(o.gap&&$('#c-gap'))lineChart($('#c-gap'),{height:215,ml:54,x:{type:'num',fmt:'int',min:0},y:{fmt:'ahead'},crosshair:true,hlines:[{y:0}],
    series:o.gap.map((e,i)=>({name:e.name,color:i||!/plan/.test(e.name)?'var(--s1)':'var(--s2)',width:i?2:3,dots:e.v.length<15,r:3.5,points:e.v.map((y,k)=>({x:k,y,title:k?'km '+k:'Start'}))}))});
  if(o.ed&&$('#c-ed')){let k=0;
    lineChart($('#c-ed'),{height:280,x:{type:'num',fmt:'int'},y:{fmt:'pace',invert:true},crosshair:true,series:o.ed.map(e=>({name:e.name,color:e.this?'var(--s2)':C[k++],width:e.this?3:2,dots:e.v.length<15,points:e.v.map((v,i)=>({x:i+1,y:v,title:'km '+(i+1)}))}))})}}
const endOf=S=>{const e=S[S.length-1][0];return Math.max(e,Math.round(e*10)/10)};  // 9.99 → 10, so the axis has its last mark
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v)),near=(S,d)=>{let a=0,b=S.length-1;while(a<b){const m=(a+b)>>1;if(S[m][0]<d)a=m+1;else b=m}return a&&d-S[a-1][0]<S[a][0]-d?a-1:a};
// the map, the charts and the table's rows show the same place: a line across the other charts, a dot on the map, a band for the chosen row
function follow(o,map){const S=o.s,ch=['#c-pace','#c-hr','#c-alt'].map(k=>$(k)).filter(Boolean),card=ch[0].parentNode,end=endOf(S),L=46,R=18;card.classList.add('linked');
  const over=c=>ch.map(r=>{const d=document.createElement('div');d.className=c;d.hidden=true;card.append(d);return d}),cur=over('cur'),band=over('sel');let sel=null;
  const place=(d,r,a,b)=>{const g=r.querySelector('svg');if(!g)return;const q=g.getBoundingClientRect(),c=card.getBoundingClientRect(),X=v=>q.left-c.left+L+clamp(v/end,0,1)*(q.width-L-R);
    d.hidden=false;d.style.top=q.top-c.top+12-card.clientTop+'px';d.style.height=q.height-40+'px';d.style.left=X(a)-card.clientLeft+'px';if(b!=null)d.style.width=Math.max(2,X(b)-X(a))+'px'};
  const show=(d,from)=>{ch.forEach((r,i)=>{if(d==null||from===r)cur[i].hidden=true;else place(cur[i],r,d)});if(map&&from!=='map')map.mark(d)};
  const bands=()=>ch.forEach((r,i)=>{if(sel)place(band[i],r,...sel);else band[i].hidden=true});
  for(const r of ch){r.addEventListener('pointermove',e=>{const q=r.getBoundingClientRect(),d=(e.clientX-q.left-L)/(q.width-L-R)*end;show(d<0||d>end?null:d,r)});r.addEventListener('pointerleave',()=>show(null,r))}
  const rows=[...document.querySelectorAll('#run tr[data-x]')],pick=tr=>{sel=tr?tr.dataset.x.split(',').map(Number):null;rows.forEach(x=>x.classList.toggle('on',x===tr));bands();if(map)map.zoomTo(sel)};
  for(const tr of rows){const f=()=>{pick(tr.classList.contains('on')?null:tr);if(sel&&map&&innerWidth<=820)map.box.scrollIntoView({block:'center',behavior:'smooth'})};
    tr.addEventListener('click',f);tr.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();f()}})}
  if(map){map.onmark=d=>show(d,'map');map.onreset=()=>pick(null)}
  new ResizeObserver(()=>{if(card.isConnected&&sel)requestAnimationFrame(bands)}).observe(card)}
// streets come from assets/streets/, only for races (build/streets.py); asked for once per page
const ST={};function STREETS(k,d){ST[k].data=d;ST[k].then.forEach(f=>f(d));ST[k].then=[]}
function streets(k,f){if(ST[k]&&ST[k].data)return f(ST[k].data);if(ST[k])return ST[k].then.push(f);ST[k]={then:[f]};const s=document.createElement('script');s.src='assets/streets/'+encodeURIComponent(k)+'.js?'+DATA.v;
  s.onload=()=>s.remove();s.onerror=()=>{s.remove();delete ST[k]};document.body.appendChild(s)}
function routeMap(box,o){const S=o.s,P=o.r,end=P[P.length-1][2],at=P.map(p=>S[near(S,p[2])]),ox=o.osm?o.osm.x:0,oy=o.osm?o.osm.y:0;
  const svg=el('svg',{role:'img','aria-label':'Map of the route'},box),gS=el('g',{},svg),gN=el('g',{},svg),gR=el('g',{},svg),gM=el('g',{class:'mk'},svg),gB=el('g',{},svg),
    ring=el('circle',{r:7,style:'fill:var(--card);stroke:var(--ink);stroke-width:3;display:none;pointer-events:none'},svg);
  const ext=q=>{const x=q.map(p=>p[0]),y=q.map(p=>p[1]);return [Math.min(...x),Math.max(...x),Math.min(...y),Math.max(...y)]};
  const fit=(e,m)=>{const W=box.clientWidth,H=box.clientHeight,k=Math.min((W-2*m)/Math.max(e[1]-e[0],60),(H-2*m)/Math.max(e[3]-e[2],60));return {k,x:W/2-k*(e[0]+e[1])/2,y:H/2-k*(e[2]+e[3])/2}};
  let mode=1,V=null,home=null,moved=false,sel=null,roads=[],names=[],raf=0,anim=0;
  const planAt=d=>{let v=null;for(const p of o.plan||[])if(p[0]<=d+.03)v=p[1];return v},val=i=>{const s=at[i];if(mode!==4)return s[mode];const p=planAt(P[i][2]);return s[1]==null||p==null?null:s[1]-p};
  const scale=()=>{if(mode===4)return {t:[-15,-5,5,15],c:['var(--z5)','var(--z2)','var(--ink-3)','color-mix(in srgb,var(--s2) 60%,var(--card))','var(--s2)'],a:'ahead',b:'behind'};
    const v=P.map((_,i)=>val(i)).filter(x=>x!=null).sort((a,b)=>a-b),z=[1,2,3,4,5].map(i=>`var(--z${i})`),q=f=>v[Math.floor(v.length*f)],fm=mode===1?FMT.pace:x=>Math.round(x)+(mode===2?' bpm':' m');
    return {t:[.2,.4,.6,.8].map(q),c:mode===1?z.reverse():z,a:fm(q(.05)),b:fm(q(.95))}};
  let C=scale();const col=i=>{const v=val(i);return v==null?'var(--ink-3)':C.c[C.t.filter(t=>v>=t).length]};
  const key=()=>{$('#c-key').innerHTML=C.a+' <span class="zk">'+C.c.map(c=>`<i style="background:${c}"></i>`).join('')+'</span> '+C.b};
  const X=p=>V.x+p[0]*V.k,Y=p=>V.y+p[1]*V.k;
  function draw(){const W=box.clientWidth,H=box.clientHeight,z=V.k/home.k,lw=clamp(3.5+z*.5,4,7),m=1/V.k;  // m: metres per pixel
    gS.setAttribute('transform',`translate(${V.x-ox*V.k} ${V.y-oy*V.k}) scale(${V.k})`);
    for(const [p,w,c] of roads){p.style.strokeWidth=clamp(w/m,c==='d'?.5:c==='c'?.9:1.4,c==='d'?9:16);p.style.opacity=c==='d'?clamp(1.25-m/14,.25,1):1}
    for(const g of [gR,gM,gN,gB])g.replaceChildren();
    const inSel=i=>!sel||(P[i][2]>=sel[0]-.01&&P[i][2]<=sel[1]+.01),pt=i=>X(P[i]).toFixed(1)+' '+Y(P[i]).toFixed(1);
    el('path',{d:'M'+P.map((_,i)=>pt(i)).join('L'),style:`stroke:var(--card);stroke-width:${lw+4}`},gR);
    for(let i=1;i<P.length;){const c=col(i),s=inSel(i)&&inSel(i-1);let d='M'+pt(i-1);do{d+='L'+pt(i);i++}while(i<P.length&&col(i)===c&&(inSel(i)&&inSel(i-1))===s);el('path',{d,style:`stroke:${c};stroke-width:${lw};opacity:${s?1:.22}`},gR)}
    const put=[],dot=(p,t,f)=>{const x=X(p),y=Y(p);put.push([x,y]);el('circle',{cx:x,cy:y,r:9.5,style:`fill:${f||'var(--card)'};stroke:var(--ink-2);stroke-width:1`},gM);el('text',{x,y:y+4,'text-anchor':'middle',text:t,style:f?'fill:#fff':''},gM)};
    const ends=[P[0],P[P.length-1]].map(p=>[X(p),Y(p)]),every=z>3?1:end>25?5:end>12?2:1;
    for(let n=every,i=0;n<end-.05;n+=every){while(i<P.length-1&&P[i][2]<n)i++;const x=X(P[i]),y=Y(P[i]);if(x<-9||y<-9||x>W+9||y>H+9)continue;if([...ends,...put].every(q=>Math.hypot(q[0]-x,q[1]-y)>19))dot(P[i],String(n))}  // marks that would overlap are left out
    dot(P[P.length-1],'F','#52514e');dot(P[0],'S','#15803d');
    const used=[];for(const n of names){if(m>(n[4]==='c'?5:n[4]==='b'?9:12))continue;if(used.length>20)break;const x=V.x+(n[1]-ox)*V.k,y=V.y+(n[2]-oy)*V.k,w=n[0].length*3.1;if(x<w||x>W-w||y<14||y>H-26)continue;
      let a=n[3];if(a>90)a-=180;if(a<-90)a+=180;const rx=Math.abs(Math.cos(a/57.3))*w+9,ry=Math.abs(Math.sin(a/57.3))*w+9;
      if(used.some(u=>Math.abs(u[0]-x)<u[2]+rx&&Math.abs(u[1]-y)<u[3]+ry)||put.some(u=>Math.abs(u[0]-x)<rx+8&&Math.abs(u[1]-y)<ry+8))continue;
      used.push([x,y,rx,ry]);el('text',{x,y:y+4,'text-anchor':'middle',text:n[0],transform:`rotate(${a} ${x} ${y})`},gN)}
    const mi=DATA.unit!=='km',u=mi?1609.34:1000,len=[.05,.1,.2,.5,1,2,5,10,20].filter(v=>v*u*V.k<=110).pop()||.05,px=len*u*V.k;
    el('path',{d:`M10 ${H-16}v5h${px.toFixed(1)}v-5`,style:'stroke:var(--ink-2);stroke-width:1.5'},gB);el('text',{x:10+px/2,y:H-16,'text-anchor':'middle',text:mi?len+' mi':len<1?len*1000+' m':len+' km'},gB)}
  // the map ends where its streets do (without streets, where the whole route's view does), and never goes far from the route
  let far=null;const keep=v=>{const W=box.clientWidth,H=box.clientHeight,k=Math.max(v.k,home.k),e=ext(P),lim=far||[-home.x/home.k,-home.y/home.k,(W-home.x)/home.k,(H-home.y)/home.k],c=v.k<k?[(W/2-home.x)/home.k,(H/2-home.y)/home.k]:[(W/2-v.x)/k,(H/2-v.y)/k];
    const ax=(c,half,a,b,lo,hi)=>{c=clamp(c,a-500,b+500);return hi-lo>=2*half?clamp(c,lo+half,hi-half):(a+b)/2};
    return {k,x:W/2-k*ax(c[0],W/2/k,e[0],e[1],lim[0],lim[2]),y:H/2-k*ax(c[1],H/2/k,e[2],e[3],lim[1],lim[3])}};
  const redraw=()=>{cancelAnimationFrame(raf);raf=requestAnimationFrame(()=>{if(box.isConnected)draw()})};
  const zoom=(f,x,y)=>{cancelAnimationFrame(anim);const k=clamp(V.k*f,home.k,Math.max(home.k*4,1.2));f=k/V.k;V=keep({k,x:x-(x-V.x)*f,y:y-(y-V.y)*f});moved=k>home.k*1.001;redraw()};
  const go=to=>{cancelAnimationFrame(anim);if(matchMedia('(prefers-reduced-motion:reduce)').matches){V=to;return redraw()}const a={...V},t0=performance.now();
    const st=now=>{if(!box.isConnected)return;const q=clamp((now-t0)/350,0,1),e=1-Math.pow(1-q,3),k=a.k*Math.pow(to.k/a.k,e),r=Math.abs(to.k/a.k-1)<1e-6?e:(k-a.k)/(to.k-a.k);V=q===1?{...to}:{k,x:a.x+(to.x-a.x)*r,y:a.y+(to.y-a.y)*r};draw();if(q<1)anim=requestAnimationFrame(st)};anim=requestAnimationFrame(st)};
  const me={box,mark(d){ring.style.display=d==null?'none':'';if(d==null)return;let i=0;while(i<P.length-1&&P[i][2]<d)i++;ring.setAttribute('cx',X(P[i]));ring.setAttribute('cy',Y(P[i]))},
    zoomTo(s){const q=s?P.filter(p=>p[2]>=s[0]-.01&&p[2]<=s[1]+.01):[];sel=q.length>1?s:null;moved=!!sel;if(sel){const t=fit(ext(q),55);t.k>1.2&&(t.x+=(t.k-1.2)*(ext(q)[0]+ext(q)[1])/2,t.y+=(t.k-1.2)*(ext(q)[2]+ext(q)[3])/2,t.k=1.2);go(keep(t))}else go({...home})},onmark(){},onreset(){}};
  const xy=e=>{const r=box.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]},zb=document.createElement('div');zb.className='zoom';box.append(zb);
  for(const [t,l,f] of [['+','Zoom in',()=>zoom(1.6,box.clientWidth/2,box.clientHeight/2)],['−','Zoom out',()=>zoom(1/1.6,box.clientWidth/2,box.clientHeight/2)],['⤢','Whole route',()=>me.onreset()]]){
    const b=document.createElement('button');b.type='button';b.textContent=t;b.title=l;b.setAttribute('aria-label',l);b.onclick=f;zb.append(b)}
  box.addEventListener('wheel',e=>{if(!e.ctrlKey&&!e.metaKey)return;e.preventDefault();zoom(Math.exp(-e.deltaY*.0035),...xy(e))},{passive:false});svg.addEventListener('dblclick',e=>zoom(2,...xy(e)));
  // a mouse drags; on a touch screen one finger scrolls the page and two move the map
  let g=null,tc=null;svg.addEventListener('pointerdown',e=>{if(e.pointerType==='touch'||e.button)return;g=[e.clientX,e.clientY];svg.setPointerCapture(e.pointerId);svg.classList.add('drag');cancelAnimationFrame(anim)});
  const drop=()=>{g=null;svg.classList.remove('drag')};svg.addEventListener('pointerup',drop);svg.addEventListener('pointercancel',drop);
  const two=e=>{const a=xy(e.touches[0]),b=xy(e.touches[1]);return [(a[0]+b[0])/2,(a[1]+b[1])/2,Math.hypot(a[0]-b[0],a[1]-b[1])]};
  box.addEventListener('touchstart',e=>{if(e.touches.length===2){e.preventDefault();tc=two(e)}},{passive:false});
  box.addEventListener('touchmove',e=>{if(e.touches.length!==2||!tc)return;e.preventDefault();const n=two(e);V={...V,x:V.x+n[0]-tc[0],y:V.y+n[1]-tc[1]};zoom(n[2]/tc[2],n[0],n[1]);tc=n},{passive:false});box.addEventListener('touchend',()=>{tc=null});
  svg.addEventListener('pointermove',e=>{if(g){V=keep({...V,x:V.x+e.clientX-g[0],y:V.y+e.clientY-g[1]});g=[e.clientX,e.clientY];moved=true;hideTip();me.mark(null);me.onmark(null);return redraw()}
    const [x,y]=xy(e);let b=-1,bd=26;P.forEach((p,i)=>{const q=Math.hypot(X(p)-x,Y(p)-y);if(q<bd){bd=q;b=i}});if(b<0){hideTip();me.mark(null);return me.onmark(null)}
    me.mark(P[b][2]);me.onmark(P[b][2]);const s=at[b];showTip(e,P[b][2].toFixed(1)+' '+DATA.unit,[{color:col(b),value:FMT.pace(s[1]),label:'pace'}].concat(s[2]?[{value:FMT.bpm(s[2]),label:'bpm'}]:[],s[3]!=null?[{value:s[3]+' m',label:'elevation'}]:[]))});
  svg.addEventListener('pointerleave',()=>{hideTip();me.mark(null);me.onmark(null)});
  $('#c-mode').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;mode=+b.dataset.m;C=scale();key();$('#c-mode').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));draw()});
  $('#c-hint').textContent=matchMedia('(pointer:coarse)').matches?'Two fingers to move and zoom':'Drag to move, Ctrl + wheel to zoom';key();
  if(o.osm)streets(o.osm.key,d=>{if(!box.isConnected)return;for(const [k,c] of [['p','var(--park)'],['w','var(--water)']])if(d.roads[k])el('path',{d:d.roads[k],style:`fill:${c}`},gS);if(d.roads.s)el('path',{d:d.roads.s,style:'stroke:var(--water);stroke-width:3'},gS);
    for(const [k,w] of [['d',7],['c',10],['b',14],['a',18]])if(d.roads[k])roads.push([el('path',{d:d.roads[k],style:'stroke:var(--road)'},gS),w,k]);names=d.names;if(d.far)far=[d.far[0]-ox,d.far[1]-oy,d.far[2]-ox,d.far[3]-oy];if(V)draw()});
  new ResizeObserver(()=>{if(!box.isConnected||!box.clientWidth)return;home=fit(ext(P),26);V=!V||!moved?{...home}:keep(V);draw()}).observe(box);return me}
function load(id){hideTip();const s=document.createElement('script');s.src='assets/runs/'+encodeURIComponent(id)+'.js?'+DATA.v;
  s.onload=()=>s.remove();s.onerror=()=>{s.remove();if(id===CUR.id)$('#run').innerHTML='<h1>Run</h1><p>There is no data for this run here. Run pages are made when the pages are built, so build them on this device, or copy <code>assets/runs/</code> too.</p>'};document.body.appendChild(s)}
function go(){const id=decodeURIComponent(location.hash.slice(1))||DATA.latest;if(!id||id===CUR.id)return;CUR.id=id;if(location.hash)scrollTo(0,0);load(id)}
addEventListener('hashchange',go);setTimeout(go,0);  // after page.js: inside Obsidian it puts the # in place
"""


def write_runs():
    """assets/runs/: a file per run and per goal race; files of runs that are gone are removed."""
    OUT.mkdir(parents=True, exist_ok=True)
    docs = {r["id"]: race_doc(r, RACE_BY_ID[r["id"]]) if r["id"] in RACE_BY_ID else run_doc(r) for r in RUNS}
    for g in RACES_DOC["goals"]:
        rc = next((x for x in RACES_DOC["races"] if x["date"] == g["date"] and x["id"] in BY_ID), None)
        docs[f'race-{g["date"]}'] = rc["id"] if rc else goal_doc(g)
    for i, doc in docs.items():
        if isinstance(doc, dict):
            doc = {k: v for k, v in doc.items() if v}
            if KM_PER_UNIT != 1:
                doc["html"] = doc["html"].replace("min/km", "min/mi")
        text = f"RUN({json.dumps(i)},{json.dumps(doc, ensure_ascii=False, separators=(',', ':'))})\n"
        f = OUT / f"{i}.js"
        if not f.exists() or f.read_text() != text:
            f.write_text(text)
    write_streets({x["osm"]["key"] for x in docs.values() if isinstance(x, dict) and x.get("osm")})
    for f in OUT.glob("*.js"):
        if f.stem not in docs:
            f.unlink()
    return docs


def run_page():
    docs = write_runs()
    latest = RUNS[-1]["id"] if RUNS else next(iter(docs), None)
    body = '<div id="run"><h1>Run</h1>' + ("" if docs else "<p>Each of your runs gets a page here, from your first one on.</p>") + "</div>"
    return page("run.html", "Run", "One run or race: what was planned, how it went, charts and route.", body,
                {"latest": latest, "unit": DIST_U, "lt1": LT1, "v": re.sub(r"\D", "", RUNS_DOC.get("generated") or "")}, RUN_JS, UPDATED, toc=False)
