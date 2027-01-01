"""reviews.html: every training review, the weekly score, observations."""

import json
import math
import re
import statistics as st
from collections import Counter
from datetime import date, timedelta
from html import escape

from config import EASY_SHARE, LT1, LTHR
from config import REF_HR
from phases import THRESHOLD_FOCUS
from .common import shown, CLIMB_GRADE, CLIMB_SEG, DATA, DAYS, DIST_U, TEAM, team_txt, OBS, OBS_BODY_TAGS, OTHER, PHASES, PLAN, REVIEWS, RUNS, UPDATED, V150_AIM, V150_BY, V150_DAYS, V150_MIN, V150_ROUGH, V150_TYPES, v150_why, V150_WARN, box, day, dist_txt, fdate, pace, page, parts_txt, points, rich, run_link, score_badge, score_cls, table, v150_cls, v150_delta, v150_review, v150_txt, v150_weekly, weekly_km
from .load import BUCKETS, BUCKET_I, BUCKET_NAME, lb_bullet, mix_cell
from .fitness import rep_hrr_cell
from .races import QUAL_FAST_ZERO, QUAL_HR_ZERO, QUAL_SLOW_ZERO, QUAL_TOL, race_execution, race_rating, rating_badge
from .weeks import RACE_RUNS, RUN_SESSIONS, plan_week, week_days


# ══ reviews.html ═════════════════════════════════════════════════════════════

FOLLOW = {"done": ("good", "Done"), "partly": ("warn", "Partly"), "not": ("bad", "Not done"), "n/a": ("", "Didn't apply")}
MODE_LABEL = {"weekly": "Weekly check-in", "block": "Block review", "race": "Race debrief", "marathon decision": "Marathon decision"}


def easy_runs(start: date, end: date):
    """(easy, total) over easy/steady/long runs with HR in [start, end): easy = ≥ EASY_SHARE of the HR time ≤ LT1
    (strides left out), the plan's check; runs without easy_share fall back to median HR ≤ LT1."""
    sel = [r for r in RUNS if start <= day(r) < end and r["type"] in ("easy", "steady", "long") and r.get("hr_med")]
    ok = lambda r: r["easy_share"] >= EASY_SHARE if r.get("easy_share") is not None else r["hr_med"] <= LT1
    return sum(1 for r in sel if ok(r)), len(sel)


def run_v150_cell(x):
    """A run's own pace at the reference HR for the runs table; ≈ and a tooltip when it rests on little steady running near it."""
    v = x.get("v150") if x["type"] in V150_TYPES and 2.0 < (x.get("v150") or 0) < 5 else None
    if not v:
        why = v150_why(x)
        return f'<span class="rough" title="No value: {escape(why)}">–</span>' if why else "–"
    if x.get("v150_rough"):
        return (f'<span class="rough" title="Rough: only {x.get("v150_min", "?")} min of steady running near {REF_HR} bpm '
                f'(10+ is reliable), so this can be noise">≈ {pace(1000 / v)}</span>')
    return pace(1000 / v)


def drift_cell(x):
    """Drift for the runs table; short runs get a ≈ and a tooltip, since their halves are only a few minutes long."""
    d = x.get("decoupling")
    if d is None:
        return "–"
    if x.get("decoupling_rough"):
        return (f'<span class="rough" title="Rough: only {x.get("decoupling_min", "?")} min measured after the warm-up '
                f'(30+ is reliable), so this can be noise">≈ {d:.1f}%</span>')
    return f"{d:.1f}%"


def review_runs(r):
    """Every run and team-sport session in the reviewed weeks, built from the data (not typed into the review)."""
    rows = []
    for wk in r["weeks"]:
        s0 = date.fromisoformat(wk)
        ev = [(r_["start_local"], "run", r_) for r_ in RUNS if s0 <= day(r_) < s0 + timedelta(days=7)]
        ev += [(a["start_local"], "team", a) for a in OTHER if a["sport"] in TEAM and s0 <= date.fromisoformat(a["start_local"][:10]) < s0 + timedelta(days=7)]
        for t, kind, x in sorted(ev, key=lambda e: e[0]):
            d = fdate(t[:10])
            if kind == "team":
                rows.append([d, f'{TEAM[x["sport"]]["emoji"]} {TEAM[x["sport"]]["label"]}' + (f" · {x['played'] / 60:.0f}' played" if x.get("played") else ""), "–", "–", "–", f'{x["avg_hr"]:.0f}' if x.get("avg_hr") else "–", "–", "–", '<span class="small">medium session</span>'])
                continue
            km = (x.get("distance") or 0) / 1000
            pc = pace(x["moving_time"] / km) if km and x.get("moving_time") else "–"
            hr = x.get("hr_med")
            if x["type"] in ("easy", "steady", "long") and hr:
                share = x.get("easy_share")
                verdict = (f'<span class="st warn">above {LT1}</span>' if hr > LT1 else
                           f'<span class="st warn" title="median HR ≤ {LT1}, but less than 80% of the time below it">borderline</span>' if share is not None and share < EASY_SHARE else
                           '<span class="st good">easy</span>')
            elif x["type"] == "race" and (rc := RACE_RUNS.get(x["id"])) and (rt := race_rating(rc)):
                verdict = f'<span class="small">race</span> {rating_badge(rt)}'
            else:
                verdict = f'<span class="small">{escape(x["type"])}</span>' + rep_hrr_cell(x)
            rows.append([d, run_link(x["id"], x["name"]), dist_txt(km, ".1f", False), pc, run_v150_cell(x), hr or "–",
                         f'{100 * x["easy_share"]:.0f}%' if x.get("easy_share") is not None else "–", drift_cell(x), verdict])
    if not rows:
        return '<p class="small">No runs or matches in these weeks.</p>'
    # the full explanation of these columns is written once on the page (READING_LEGEND); headers link to it
    return hint_th(table(["Date", "Activity", DIST_U, "Pace", f"Pace @{REF_HR}", "Median HR", f"≤ {LT1}", "Drift", ""], rows, num_cols=(2, 3, 4, 5, 6, 7)), {
        f"≤ {LT1}": ("runs-legend", f"share of running time at or below LT1 ({LT1} bpm), strides left out"),
        f"Pace @{REF_HR}": ("runs-legend", f"this run's own pace at {REF_HR} bpm (easy, steady and long runs only); ≈ = rough, under 10 min of steady running near {REF_HR} bpm"),
        "Drift": ("runs-legend", "HR creeping up at the same pace; under 5% = aerobic. ≈ = rough (short run)")})


def hint_th(html, hints):
    """Turn table headers into ⓘ links to their explanation at the end of the page: {header: (anchor id, hover reminder)}."""
    for h, (anchor, tip) in hints.items():
        link = f'<a class="hint" href="#{anchor}" title="{escape(tip)}">{escape(h)} ⓘ</a>'
        html = html.replace(f'<th class="n">{escape(h)}</th>', f'<th class="n">{link}</th>').replace(f'<th>{escape(h)}</th>', f'<th>{link}</th>')
    return html


DRIFT_EXAMPLES = 10  # latest runs with a drift value shown in the worked examples under Drift


def drift_fold():
    """Folded worked example under Drift (Reading this page): each half's pace, HR and metres per heartbeat for the latest runs."""
    rs = [r for r in RUNS if r.get("drift_halves")][-DRIFT_EXAMPLES:][::-1]
    if not rs:
        return ""
    half = lambda v, h: f"{pace(1000 / v)} @ {h:.0f} → {v / h * 60:.2f}"
    rows = [[fdate(r["start_local"][:10]), run_link(r["id"], r["name"]), half(*r["drift_halves"][0]), half(*r["drift_halves"][1]), drift_cell(r)]
            for r in rs]
    return ('<details><summary>How drift is worked out, with your latest runs</summary>'
            '<p>The time after the warm-up (strides left out) is split into two halves of equal length. For each half, '
            '<b>efficiency</b> = average speed ÷ average HR, shown here as <b>metres per heartbeat</b> (m/s ÷ bpm × 60): '
            '1.05 means each beat moved you 1.05 m. <b>Drift</b> = how much of that the second half lost: (1st − 2nd) ÷ 1st × 100. '
            'It shows up as HR rising at the same pace or, when you hold an HR cap, as the pace slowing at the same HR: both count the same.</p>'
            + table(["Date", "Run", "1st half: pace @ HR → m/beat", "2nd half", "Drift"], rows, num_cols=(4,))
            + f'<p>Efficiency going up from run to run is the same progress that pace at {REF_HR} bpm shows, from another angle.</p></details>')


RUNS_LEGEND = (f'<div id="runs-legend" data-toc="Runs tables"><b>Runs tables</b><ul>'
               f'<li><b>Pace @{REF_HR}</b>: this run\'s own pace at {REF_HR} bpm, from its steady segments (as on the Fitness chart). Only easy, steady and long runs: '
               'on quality sessions the jogs after hard reps read too slow. One run is ±20–30 s/km, so read the trend from the summary table\'s 60-day median, not from one row.'
               '<ul><li><b>≈</b>: rough, under 10 min of steady running at 135–165 bpm (hover for the minutes). Such runs landed a median 35 s/km from their neighbours, against 19 s/km for the rest.</li></ul></li>'
               f'<li><b>≤ {LT1}</b>: share of running time at or below LT1 ({LT1} bpm), strides left out. 80% or more = easy.</li>'
               '<li><b>Drift</b>: HR creeping up at the same pace, measured after a 10-min warm-up and without the strides. Under 5% = aerobic.'
               '<ul><li><b>–</b>: not measured on interval sessions and very uneven runs (hills with walking), where pace swings hide it.</li>'
               '<li><b>≈</b>: rough, less than 30 min measured (shorter than a plain 40-min run), so it can be noise. Hover for the minutes.</li></ul>'
               + drift_fold() + '</li>'
               '<li><b>HR ↓</b> (last column, quality sessions): median HR drop in the minute after each rep of the main set, while jogging; hover for each rep. '
               'Bigger = faster recovery; compare the same kind of session only.'
               + (' More on <a href="fitness.html#rep-recovery">Fitness → Recovery between reps</a>.' if shown("fitness.html") else "") + '</li>'
               '</ul></div>')


def review_body(r, answer, compact=False):
    """One review: the quick read first (runs, went well / watch out, changes, watch items), the long version in a fold.
    `answer` is the next (newer) entry, whose follow_up says how the watch items went.
    compact (older reviews): only the verdict and the runs show; went well / watch out, changes and watch items join the fold."""
    ul = lambda xs: "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in xs) + "</ul>"
    out = f'<p class="verdict">{escape(r["verdict"])}</p>'
    out += review_runs(r)
    mid = '<div class="grid two">'
    mid += box("tip", "Went well", points(r["wins"], "good") if r.get("wins") else "<p>Nothing noted.</p>")
    mid += box("warn", "Watch out", points(r["flags"], "warn") if r.get("flags") else "<p>Nothing flagged.</p>")
    mid += "</div>"
    mid += box("abs", "Plan changes", ul(r["changes"]) if r["changes"] else "<p>None.</p>")
    if r.get("watch_next"):
        if answer and answer.get("follow_up"):
            rows = "".join(f'<li><span class="st {FOLLOW.get(f["status"], ("", ""))[0]}"><b>{FOLLOW.get(f["status"], ("", f["status"]))[1]}</b></span> '
                           f'{escape(f["item"])}<div class="small">{escape(f["outcome"])}</div></li>' for f in answer["follow_up"])
            mid += box("note", f'What to watch, and how it went (answered {fdate(answer["date"])})', f'<ul class="follow">{rows}</ul>')
        else:
            mid += box("note", "What to watch next", ul(r["watch_next"]) + '<p class="small">The next review answers each of these.</p>')

    full = ""
    if compact:
        full = mid
    else:
        out += mid
    lb = r.get("load_balance")
    if lb:
        targets = PHASES.on(date.fromisoformat(r["date"])).targets
        full += ('<h4>Load balance, last 28 days</h4><div class="bullets">'
                 + "".join(lb_bullet(targets, key, nm, c, lb[key], "" if lb.get("low_sample") else (lb.get("status") or {}).get(key, "")) for key, nm, c in BUCKETS)
                 + '<div class="axis"><span></span><div><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div><span></span></div></div>'
                 + ('<p class="small">Fewer than 6 activities: read as a direction, the rules were not applied on it.</p>' if lb.get("low_sample") else ""))
    if r.get("readiness"):
        full += f'<h4>Readiness</h4><p>{escape(r["readiness"])}</p>'
    notes = r.get("notes")
    if notes:
        if isinstance(notes, list):
            notes = {"other": notes}
        if notes.get("other"):
            full += '<h4>Context and decisions</h4><ul class="pts notes">' + "".join(f"<li>{rich(x)}</li>" for x in notes["other"]) + "</ul>"
    if r.get("coros"):
        full += f'<h4>On the watch (COROS)</h4><p>{escape(r["coros"])}</p>'
    if full:
        what = ("went well / watch out, changes, what to watch, " if compact else "") + "load balance, readiness, context, COROS"
        out += f'<details class="full"><summary>Full review: {what}</summary>{full}</details>'
    return out


# ── weekly score ─────────────────────────────────────────────────────────────
# 0–100 per week, computed from the data: how well the week executed the plan. Readiness (HRV, sleep) is left out on purpose.
SCORE_PARTS = [("easy", "easy", 40), ("mix", "intensity", 25), ("sessions", "plan", 35)]
EASY_ZERO = 0.6                                # easy: share of time ≤ LT1 that scores 0 (EASY_SHARE scores full)
MIX_ZERO = 25                                  # intensity: percentage points outside the phase band that score 0
# intensity: (bucket, the side of its phase band that costs points, only in phases built around threshold work?).
# High aerobic short only counts in those (phases.py → THRESHOLD_FOCUS); in base and marathon an all-easy week is the point.
MIX_CHECKS = [("low", "short", False), ("high", "short", True), ("anaerobic", "over", False)]
PLAN_FULL, PLAN_ZERO = (0.9, 1.15), (0.5, 1.6)  # plan: share of a session's prescription for full marks / for 0
TIME_CAP, TIME_ZERO = 1.2, 2.0                 # plan: week's running time vs planned where the part starts shrinking / reaches 0
STRIDE_S = 80                                  # plan: one stride (20") + its walk-back, added to a "+ N strides" prescription


def _mmss(s: str) -> int:
    m, s_ = s.split(":")
    return int(m) * 60 + int(s_)


def quality_execution(txt, run):
    """How a quality session's reps matched their prescription: (0..1, note or None), or None when it can't be read.
    The main set is the first "N×M'" / "N×X km" / "N×X m" in the session text; its target is the first pace after it
    ("4:35–4:45", or "4:35" = ± QUAL_TOL) and an optional "HR ≤ N". The reps are the watch's laps of that length
    (lap_reps, since 2026-11-22), else the N fastest non-overlapping windows in the 15 s rep_trace (trace_reps). Each rep: pace inside the range = full, 0 at QUAL_FAST_ZERO
    s/km faster or QUAL_SLOW_ZERO slower, times (1 − share of its time above the HR cap / QUAL_HR_ZERO)."""
    tr = run.get("rep_trace")
    m = re.search(r"(\d+)\s*×\s*(\d+(?:\.\d+)?)\s*(km|m\b|')", txt)
    if not tr or not m:
        return None
    n, size, unit = int(m.group(1)), float(m.group(2)), m.group(3)
    rest = txt[m.end():].split("/")[0]
    p = re.search(r"(\d:\d\d)(?:\s*[–-]\s*(\d:\d\d))?", rest)
    cap = re.search(r"HR ≤ (\d+)", txt)
    if not p and not cap:
        return None
    lo, hi = (_mmss(p.group(1)), _mmss(p.group(2) or p.group(1))) if p else (None, None)
    if p and not p.group(2):
        lo, hi = lo - QUAL_TOL, hi + QUAL_TOL
    cap = int(cap.group(1)) if cap else None
    target_len = size * 60 if unit == "'" else size * (1000 if unit == "km" else 1)
    reps = lap_reps(run.get("laps"), n, unit == "'", target_len, tr)
    if reps is None:
        reps = trace_reps(tr, n, unit, size)
    if not reps:
        return None
    scores, over = [], []
    for pc, hrs in reps:
        f = 1.0
        if lo is not None:
            f = max(0.0, 1 - (lo - pc) / QUAL_FAST_ZERO) if pc < lo else max(0.0, 1 - (pc - hi) / QUAL_SLOW_ZERO) if pc > hi else 1.0
        sh = sum(h > cap for h in hrs) / len(hrs) if cap and hrs else 0.0
        over.append(sh)
        scores.append(f * max(0.0, 1 - sh / QUAL_HR_ZERO))
    s = sum(scores) / n  # reps not found count as 0
    if s >= 0.999:
        return s, None
    target = (f"{pace(lo + QUAL_TOL)}" if p and not p.group(2) else f"{pace(lo)}–{pace(hi)}") if p else ""
    note = f'{re.sub(r"^[^\w(]+", "", run["name"])} ({day(run).strftime("%a %-d")}): reps ' + ", ".join(pace(r[0]) for r in reps)
    note += f" vs {target}/km" if target else ""
    if cap and any(over):
        note += f"; HR over {cap} for " + ", ".join(f"{100 * x:.0f}%" for x in over) + " of each rep"
    return s, note


LAP_TOL = 0.03  # a watch lap counts as a rep when its time (minute reps) or distance is within 3 % of the prescription


def lap_reps(laps, n, by_time, target_len, tr):
    """Reps from the watch's laps (runs.json → laps, metrics.py watch_laps): the laps whose time or distance matches the
    prescribed rep, the n fastest if more match (1 km auto-laps on a run without a structured workout), in order, as
    [(sec/km, HRs from the rep_trace inside the lap)]. None when fewer than n laps match: then the trace is used."""
    if not laps:
        return None
    match = [l for l in laps if l[2] and l[1] and abs((l[1] if by_time else l[2]) - target_len) <= LAP_TOL * target_len]
    if len(match) < n:
        return None
    match = sorted(sorted(match, key=lambda l: l[1] / l[2])[:n])
    return [(l[1] * 1000 / l[2], [x[2] for x in tr if l[0] <= x[0] <= l[0] + l[1] and x[2] is not None]) for l in match]


def trace_reps(tr, n, unit, size):
    """Fallback without usable watch laps: the n fastest non-overlapping windows of the rep's length in the 15 s
    rep_trace. Reads a few s/km slow on short reps (a 15 s grid catches part of the jog), as [(sec/km, HRs)]."""
    # every candidate window (i, j, sec/km): fixed time for minute reps, the shortest span covering the distance otherwise
    wins = []
    for i in range(len(tr)):
        if unit == "'":
            j = next((j for j in range(i + 1, len(tr)) if tr[j][0] - tr[i][0] >= size * 60), None)
        else:
            dist = size * (1000 if unit == "km" else 1)
            j = next((j for j in range(i + 1, len(tr)) if tr[j][1] - tr[i][1] >= dist), None)
        if j is None:
            break
        dm = tr[j][1] - tr[i][1]
        if dm > 0:
            wins.append((i, j, (tr[j][0] - tr[i][0]) * 1000 / dm))
    reps = []
    for w in sorted(wins, key=lambda w: w[2]):
        if len(reps) == n:
            break
        if all(w[1] <= r[0] or w[0] >= r[1] for r in reps):
            reps.append(w)
    return [(pc, [x[2] for x in tr[i:j + 1] if x[2] is not None]) for i, j, pc in sorted(reps)]


def _prescription(txt):
    """('min', 53) for "45' easy + 6 strides", ('km', 12) for "12 km long", None when it can't be read (quality, race)."""
    if m := re.match(r"(\d+)'", txt):
        strides = re.search(r"\+ (\d+) strides", txt)
        return "min", int(m.group(1)) + (int(strides.group(1)) * STRIDE_S / 60 if strides else 0)
    if m := re.match(r"(\d+(?:\.\d+)?) km", txt):
        return "km", float(m.group(1))
    return None


def _ratio_score(r):
    """Done as prescribed: full marks inside PLAN_FULL of the prescription, 0 at either end of PLAN_ZERO."""
    (lo, hi), (z_lo, z_hi) = PLAN_FULL, PLAN_ZERO
    if r < lo:
        return max(0.0, (r - z_lo) / (lo - z_lo))
    if r > hi:
        return max(0.0, 1 - (r - hi) / (z_hi - hi))
    return 1.0


def week_score(s0: date, upto: date):
    """{score, parts{key: 0..1 or None}, notes[]} for the week starting s0, counting only days up to `upto`."""
    end = min(s0 + timedelta(days=7), upto + timedelta(days=1))
    runs = sorted((r for r in RUNS if s0 <= day(r) < end), key=lambda r: r["start_local"])
    notes, parts = [], {}

    # easy discipline: easy/long runs, each scored on its share of time ≤ LT1 (80% = full, 60% = 0), weighted by time
    easy = [r for r in runs if r["type"] in ("easy", "steady", "long") and r.get("easy_share") is not None]
    if easy:
        w = sum(r.get("moving_time") or 1 for r in easy)
        parts["easy"] = sum(min(1, max(0, (r["easy_share"] - EASY_ZERO) / (EASY_SHARE - EASY_ZERO))) * (r.get("moving_time") or 1) for r in easy) / w
        notes += [f'{re.sub(r"^[^\w(]+", "", r["name"])} ({day(r).strftime("%a %-d")}): {100 * r["easy_share"]:.0f}% ≤ {LT1}' for r in easy if r["easy_share"] < EASY_SHARE]

    # intensity of the running (planned team sports are scored under plan, so their anaerobic load doesn't count here):
    # each MIX_CHECKS bucket outside its side of the phase band costs points, MIX_ZERO points outside = 0.
    # Only once the week is complete: mid-week the mix depends on which sessions came first.
    split = [0.0, 0.0, 0.0]
    for r in runs:
        if r.get("load_split"):
            split = [a + b for a, b in zip(split, r["load_split"])]
    sub = []  # intensity sub-scores; the quality sessions' execution joins them once runs are matched to sessions (below)
    if sum(split) and upto >= s0 + timedelta(days=6):
        phase = PHASES.on(s0)
        for key, side, focus_only in MIX_CHECKS if not phase.week else ():  # taper and recovery weeks: the mix isn't judged
            if focus_only and not phase.threshold_focus:
                continue
            v, (lo, hi) = 100 * split[BUCKET_I[key]] / sum(split), phase.targets[key]
            d = lo - v if side == "short" and v < lo else v - hi if side == "over" and v > hi else 0
            sub.append(max(0, 1 - d / MIX_ZERO))
            if d and phase.status(key, v) != "ok":  # a miss that rounds to the target isn't worth a note
                slightly = "" if phase.status(key, v) in ("short", "over") else f", slightly {'under' if side == 'short' else 'over'}"
                notes.append(f"running {BUCKET_NAME[key].lower()} {v:.0f}%{slightly} (target {lo}–{hi}%)")
        if sub:
            parts["mix"] = sum(sub) / len(sub)

    # plan: each planned session that is due, matched to a run (long ↔ longest run, the rest in date order) or a team-sport session
    qual = []  # execution of the quality sessions (quality_execution) and of a race plan's HR cap (race_execution), scored under intensity
    pw = plan_week(s0)
    if pw:
        days = week_days(pw)
        due = [(s0 + timedelta(days=i), x) for i, d in enumerate(DAYS) for x in days[d]
               if (x["t"] in RUN_SESSIONS or x["t"] in TEAM) and s0 + timedelta(days=i) <= upto]
        ill = any(o["tag"].startswith(("illness", "pain")) and s0 <= date.fromisoformat(o["date"]) < s0 + timedelta(days=7) for o in OBS)
        if due and ill:
            parts["sessions"] = 1.0
            notes.append("illness/pain noted this week: full plan marks")
        elif due:
            pool = list(runs)
            fb = Counter(a["sport"] for a in OTHER if a["sport"] in TEAM and s0 <= date.fromisoformat(a["start_local"][:10]) < end)
            got, tot = 0.0, 0.0
            plan_min = run_min = 0.0  # running time of the sessions with a readable prescription, plus any unplanned runs
            for dd, x in sorted(due, key=lambda t: (t[1]["t"] != "long", t[0])):  # long run first, so it takes the longest run
                wt = 2 if x["t"] == "long" else 1
                tot += wt
                if x["t"] in TEAM:
                    got += wt if fb[x["t"]] > 0 else 0
                    fb[x["t"]] -= 1
                    if fb[x["t"]] < 0:
                        notes.append(f"{dd.strftime('%a %-d')}: {TEAM[x['t']]['label'].lower()} not recorded")
                    continue
                if not pool:
                    notes.append(f"{dd.strftime('%a %-d')}: {x['txt']} not run")
                    continue
                r = (max(pool, key=lambda r: r.get("moving_time") or 0) if x["t"] == "long" else
                     next((r for r in pool if day(r) == dd and r["type"] == "race"), pool[0]) if x["t"] == "race" else pool[0])
                pool.remove(r)
                q = (quality_execution(x["txt"], r) if x["t"] == "quality" else
                     race_execution(x["txt"], r) if x["t"] == "race" else None)  # a race plan's HR cap, scored like a quality rep's
                if q:
                    qual.append(q[0])
                    notes += [q[1]] if q[1] else []
                pr = _prescription(x["txt"]) if x["t"] in ("easy", "long") else None
                if not pr:
                    got += wt
                    continue
                mins = (r.get("moving_time") or 0) / 60
                actual = mins if pr[0] == "min" else (r.get("distance") or 0) / 1000
                run_min += mins
                plan_min += pr[1] if pr[0] == "min" else mins * pr[1] / actual if actual else 0  # km prescription: planned km at the pace run
                f = _ratio_score(actual / pr[1])
                got += wt * f
                if f < 1:
                    notes.append(f"{x['txt']}: ran " + (f"{actual:.0f}'" if pr[0] == "min" else dist_txt(actual, ".0f")))
            parts["sessions"] = got / tot
            # unplanned runs add to the week's running time; above TIME_CAP of the planned time the plan part shrinks, to 0 at TIME_ZERO.
            # Unplanned team-sport sessions are noted but cost nothing, and their time never counts here.
            for r in pool:
                run_min += (r.get("moving_time") or 0) / 60
                notes.append(f'unplanned run: {re.sub(r"^[^\w(]+", "", r["name"])} ({day(r).strftime("%a %-d")})')
            for sp, n in fb.items():
                if n > 0:
                    notes.append(f"unplanned {TEAM[sp]['label'].lower()} ({n}x): noted, no points off")
            if plan_min and run_min / plan_min > TIME_CAP:
                parts["sessions"] *= max(0.0, 1 - (run_min / plan_min - TIME_CAP) / (TIME_ZERO - TIME_CAP))
                notes.append(f"running time {run_min:.0f}' vs {plan_min:.0f}' planned ({100 * run_min / plan_min:.0f}%)")

    # intensity = mean of: low aerobic vs band, anaerobic vs band, and (when there was one) the quality sessions' and races' execution
    if qual:
        parts["mix"] = (sum(sub) + sum(qual) / len(qual)) / (len(sub) + 1)

    have = [(k, wt) for k, _, wt in SCORE_PARTS if parts.get(k) is not None]
    if not have:
        return None
    score = round(sum(parts[k] * wt for k, wt in have) / sum(wt for _, wt in have) * 100)
    return {"score": score, "parts": parts, "notes": notes}


def review_score(weeks, upto: date):
    """The score of the weeks a review covers (the mean of its weeks): {score, parts[(label, points, out_of)], notes[]}."""
    ws = [x for x in (week_score(date.fromisoformat(w), upto) for w in weeks) if x]
    if not ws:
        return None
    parts = [(name, round(st.mean(x["parts"][k] for x in ws if x["parts"].get(k) is not None) * wt), wt)
             for k, name, wt in SCORE_PARTS if any(x["parts"].get(k) is not None for x in ws)]
    return {"score": round(st.mean(x["score"] for x in ws)), "parts": parts, "notes": [n for x in ws for n in x["notes"]]}


W = {k: wt for k, _, wt in SCORE_PARTS}
FOCUS_PHASES = [p for p in PHASES.used() if p.threshold_focus] or [PHASES.get(k) for k in THRESHOLD_FOCUS]
SCORE_TIP = "how the score is calculated: easy · intensity · plan"
SCORE_LEGEND = (f'<div id="score-legend" data-toc="Score"><b>Score</b><p>0–100 per week, computed from the data: how well the week followed the plan. '
                'HRV, resting HR and sleep are left out on purpose: they show how the body reacted, not what was done. '
                'Green from 80, amber from 60, red below; grey while the week is in progress. A review covering several weeks gets their mean.</p><ul>'
                f'<li><b>Easy ({W["easy"]})</b>: easy and long runs that really stayed easy. {EASY_SHARE:.0%} or more of the time ≤ {LT1} = full marks, '
                f'{EASY_ZERO:.0%} = none, weighted by run length.</li>'
                f'<li><b>Intensity ({W["mix"]})</b>: the week\'s running load against the phase\'s target band, once the week is complete '
                f'(mid-week the mix depends on which sessions came first). Too little low aerobic or too much anaerobic always costs points; '
                f'too little high aerobic only in the {" and ".join(p.name for p in FOCUS_PHASES)}, {"which are" if len(FOCUS_PHASES) > 1 else "which is"} built around threshold work. '
                f'{MIX_ZERO} points outside the band = 0. Not checked in taper and recovery weeks. ' + (f"{team_txt(sep=' and ').capitalize()} {'doesn' if len(TEAM) == 1 else 'don'}'t count here. " if TEAM else "") +
                f'In a week with a quality session, how its reps were run counts as a third check, next to those two: each rep at the prescribed pace '
                f'(a single pace = ± {QUAL_TOL} s/km) = full, 0 at {QUAL_FAST_ZERO} s/km faster or {QUAL_SLOW_ZERO} s/km slower; time above the session\'s '
                f'HR cap takes off the rest, 0 at {QUAL_HR_ZERO:.0%} of the rep. The reps are the fastest stretches of the prescribed length. '
                f'A race whose plan has an HR cap ("HR ≤ 172 on climbs") is checked the same way: 0 at {QUAL_HR_ZERO:.0%} of its time above the cap '
                f'("on climbs" = {CLIMB_SEG} m stretches rising ≥ {CLIMB_GRADE:.0%}). How the race went overall is its own rating, on Races.</li>'
                f'<li><b>Plan ({W["sessions"]})</b>: each planned session done at its prescribed length: {PLAN_FULL[0]:.0%}–{PLAN_FULL[1]:.0%} = full marks, '
                f'0 at {PLAN_ZERO[0]:.0%} or {PLAN_ZERO[1]:.0%}. Strides add {STRIDE_S}" each (the stride and its walk-back), so 45\' + 6 strides = {45 + 6 * STRIDE_S / 60:.0f}\'. The long run counts double; quality sessions' + (f' and planned {team_txt(sep=" and ")}' if TEAM else '') + ' count as done or not. '
                f'More km in the same time costs nothing. Running time over {TIME_CAP:.0%} of the plan (unplanned runs included) scales this part down, '
                f'to 0 at {TIME_ZERO:.0%}. ' + (f'Unplanned {team_txt()} is only noted. ' if TEAM else '') + 'Weeks with illness or pain noted get full plan marks.</li>'
                '<li><b>Cost points</b> under each score lists exactly what lost points.</li></ul></div>')
SUMMARY_LEGEND = (f'<div id="summary-legend" data-toc="Summary table"><b>Summary table</b><ul>'
                  f'<li><b>Load mix</b>: share of 28-day load that was low aerobic (HR ≤ {LT1}), high aerobic ({LT1}–{LTHR}) and anaerobic, '
                  'as the overview showed it on the review\'s date. A share outside the phase\'s target band has an arrow, ↑ over or ↓ short, and is bold when it\'s off by more than the margin (the load mix bars say low or high then, and close within it). '
                  'Green when all three are inside or within the margin, amber with one off (or few activities), red with two or more, no colour in a taper or recovery week (not judged).</li>'
                  f'<li><b>Pace @{REF_HR}</b>: pace at {REF_HR} bpm as the overview showed it at the end of the reviewed weeks (median of the last {V150_DAYS} days\' easy and long runs, at least {V150_MIN}; ≈ = only {V150_ROUGH}, rough), '
                  'and the change since the week before; minus = faster.' + (f' Dot as on the overview: green at or under the {V150_BY} aim ({pace(V150_AIM)}), amber to {pace(V150_WARN)}, red slower.' if V150_AIM else '') + '</li></ul></div>')
READING_LEGEND = f'<h2>Reading this page</h2><div class="small reading">{SUMMARY_LEGEND}{SCORE_LEGEND}{RUNS_LEGEND}</div>'


def score_ring(sc, draft=False):
    """Ring filled to the score, coloured by band (grey while the week is in progress)."""
    r, c = 24, 2 * math.pi * 24
    col = {"good": "var(--good)", "warn": "var(--warn)", "bad": "var(--bad)", "": "var(--ink-3)"}[score_cls(sc, draft)]
    return (f'<svg class="ring" viewBox="0 0 58 58" role="img" aria-label="score {sc["score"]} of 100">'
            f'<circle cx="29" cy="29" r="{r}" fill="none" stroke="var(--rule)" stroke-width="5"/>'
            f'<circle cx="29" cy="29" r="{r}" fill="none" stroke="{col}" stroke-width="5" stroke-linecap="round" '
            f'stroke-dasharray="{c * sc["score"] / 100:.1f} {c:.1f}" transform="rotate(-90 29 29)"/>'
            f'<text x="29" y="30" text-anchor="middle" dominant-baseline="middle" class="n{" n3" if sc["score"] >= 100 else ""}">{sc["score"]}</text></svg>')


def review_head(weeks, volume, sc, sub, draft=False, extra="", v150=None):
    """Card header: score ring, the week(s) rated, km/runs vs plan, and the score's parts plus what cost points (visible, not only on hover)."""
    wk = " and ".join(date.fromisoformat(w).strftime("%-d %b") for w in weeks)
    km_p = sum(v["planned_km"] for v in volume); km_a = sum(v["actual_km"] for v in volume)
    run_p = sum(v["planned_runs"] for v in volume); run_a = sum(v["actual_runs"] for v in volume)
    line = f'{sub} · {dist_txt(km_a, "g", False)} / {dist_txt(km_p, "g")} · {run_a} / {run_p} runs'
    if v150 and v150[0] is not None:
        line += f' · pace @{REF_HR} {v150_txt(weeks[-1], v150[0])}' + (f' ({v150_delta(v150[1])})' if v150[1] is not None else "")
    info = (f'<h3>Week{"s" if len(weeks) > 1 else ""} of {wk}{extra}</h3><div class="sub">{line}</div>'
            + (f'<div class="parts">{escape(parts_txt(sc))} <a class="hint" href="#score-legend" title="{SCORE_TIP}">ⓘ</a></div>' if sc else "")
            + (f'<div class="lost">Cost points: {escape("; ".join(sc["notes"]))}</div>' if sc and sc["notes"] else ""))
    return f'<div class="rhead">{score_ring(sc, draft) if sc else ""}<div>{info}</div></div>'


def draft_review():
    """Weeks after the last reviewed one that already have runs or team-sport sessions: an unreviewed entry built only from the data.
    Not stored in reviews.json; it disappears once /sports-run-review adds an entry covering those weeks."""
    today = date.fromisoformat(UPDATED)
    reviewed = [date.fromisoformat(w) for r in REVIEWS for w in r["weeks"]]
    if not reviewed and not PLAN["weeks"]:  # nothing to review against yet
        return None
    w = max(reviewed) + timedelta(days=7) if reviewed else date.fromisoformat(PLAN["weeks"][0]["start"])
    acts = [day(r) for r in RUNS] + [date.fromisoformat(a["start_local"][:10]) for a in OTHER]
    weeks = []
    while w <= today:
        if any(w <= d < w + timedelta(days=7) for d in acts):
            weeks.append(w)
        w += timedelta(days=7)
    if not weeks:
        return None
    wk = weekly_km()
    volume = []
    for s0 in weeks:
        pw = plan_week(s0)
        volume.append({"week": s0.isoformat(), "planned_km": pw["km"] if pw else 0, "actual_km": round(wk[s0][0], 1) if s0 in wk else 0,
                       "planned_runs": sum(1 for d in DAYS for x in week_days(pw)[d] if x["t"] in RUN_SESSIONS) if pw else 0,
                       "actual_runs": wk[s0][1] if s0 in wk else 0})
    return {"date": today.isoformat(), "weeks": [s.isoformat() for s in weeks], "volume": volume}


def draft_body(d):
    out = ('<p class="small">Not reviewed yet: rebuilt from the data at every refresh. <code>/sports-run-review</code> adds the verdict, '
           'went well / watch out, plan changes and what to watch, and this draft is replaced by that entry.</p>')
    out += review_runs(d)
    if REVIEWS and REVIEWS[0].get("watch_next"):
        out += f'<p class="small">What these weeks should show is in the <a href="#r-{REVIEWS[0]["date"]}">{fdate(REVIEWS[0]["date"])} review</a> → What to watch next.</p>'
    return out


# observation tags in three groups, shown as tinted pills (legend under the Observations heading)
OBS_GROUPS = [("body", "Body: pain, injury, illness", ("illness", "pain", *OBS_BODY_TAGS)),  # + the athlete's body-part tags
              ("signal", "Recovery signals", ("hrv", "rhr", "baseline")),
              ("test", "Tests and races", ("test", "race"))]


def obs_pill(tag):
    g = next((k for k, _, tags in OBS_GROUPS if tag.rstrip("?") in tags), "")
    return f'<span class="pill tag-{g}">{escape(tag)}</span>' if g else f'<span class="pill">{escape(tag)}</span>'


def obs_id(o):
    return f'o-{o["date"]}-{o["tag"].rstrip("?")}'


def obs_group(o):
    return next((k for k, _, tags in OBS_GROUPS if o["tag"].rstrip("?") in tags), "")


def obs_in(weeks):
    """Observations dated inside the given plan weeks (Mondays, ISO), oldest first."""
    ws = [date.fromisoformat(w) for w in weeks]
    return sorted((o for o in OBS if any(w <= date.fromisoformat(o["date"]) < w + timedelta(days=7) for w in ws)), key=lambda o: o["date"])


def obs_links(weeks):
    """Line under a review's header: one link per observation in its weeks (tag pill + headline), jumping to the card."""
    os_ = obs_in(weeks)
    if not os_:
        return ""
    links = " ".join(f'<a class="obs-jump" href="#{escape(obs_id(o))}">{obs_pill(o["tag"])} {escape(o.get("t") or o["tag"])}</a>' for o in os_)
    return f'<div class="obs-in"><span class="small">Observations:</span> {links}</div>'


def review_for(d):
    """(anchor, label) of the review card (or the draft) whose weeks hold date d, else None."""
    dd = date.fromisoformat(d)
    draft = draft_review()
    for anchor, weeks in [(f'r-{r["date"]}', r["weeks"]) for r in REVIEWS] + ([("r-draft", draft["weeks"])] if draft else []):
        for w in weeks:
            m = date.fromisoformat(w)
            if m <= dd < m + timedelta(days=7):
                return anchor, m.strftime("%-d %b")
    return None


def obs_card(o):
    """One observation on reviews.html → Observations: bold headline `t`, date · tag as a subtitle, then the optional
    lead `text` and the optional labelled `points` [{k, v}] as a list (`v` a string, or a list of strings for sub-points).
    **bold** allowed in every text."""
    md = lambda x: re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(x))
    def point(p):
        v = p["v"]
        body = md(v) if isinstance(v, str) else "<ul>" + "".join(f"<li>{md(x)}</li>" for x in v) + "</ul>"
        return f'<li><b>{escape(p["k"])}:</b> {body}</li>'
    g = obs_group(o)
    rev = review_for(o["date"])
    back = f' · <a href="#{rev[0]}">Week of {rev[1]} →</a>' if rev else ""
    return (f'<div class="card obs{f" tag-{g}" if g else ""}" id="{escape(obs_id(o))}" data-g="{g}">'
            + (f'<h3>{escape(o["t"])}</h3>' if o.get("t") else "")
            + f'<div class="small">{fdate(o["date"], True)} · {obs_pill(o["tag"])}{back}</div>'
            + (f'<p>{md(o["text"])}</p>' if o.get("text") else "")
            + (f'<ul class="obs-pts">{"".join(point(p) for p in o["points"])}</ul>' if o.get("points") else "")
            + '</div>')


# reviews.html: the observation group filter (legend buttons) and the review ↔ observation jumps (open folded reviews, clear the filter, flash the target)
OBS_JS = r"""(()=>{const bar=document.getElementById('obs-filter');if(!bar)return;
const bs=[...bar.querySelectorAll('button[data-g]')],cards=[...document.querySelectorAll('.card.obs')];
const set=g=>{bs.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.g===g)));cards.forEach(c=>c.hidden=!!g&&c.dataset.g!==g)};
bs.forEach(b=>b.addEventListener('click',()=>set(b.getAttribute('aria-pressed')==='true'?'':b.dataset.g)));
const go=()=>{const id=decodeURIComponent(location.hash.slice(1));if(!/^(o|r)-/.test(id))return;const e=document.getElementById(id);if(!e)return;
 if(e.hidden)set('');for(let p=e.closest('details');p;p=p.parentElement.closest('details'))p.open=true;e.querySelectorAll(':scope>details.fold').forEach(d=>d.open=true);
 e.scrollIntoView({block:'start'});e.classList.remove('flash');void e.offsetWidth;e.classList.add('flash')};
addEventListener('hashchange',go);if(location.hash)setTimeout(go,0)})();
"""


def reviews_page():
    newer = {r["date"]: REVIEWS[i - 1] if i else None for i, r in enumerate(REVIEWS)}
    draft = draft_review()
    hist = v150_weekly()

    def v150_cell(weeks):
        now, d = v150_review(hist, weeks)
        return (f'<span class="st {v150_cls(now)}">{v150_txt(weeks[-1], now)}</span>' + (f' <span class="small">{v150_delta(d)}</span>' if d is not None else "")) if now is not None else "–"

    rows = []
    if draft:
        lb = json.loads((DATA / "load.json").read_text())["last_28d"]
        rows.append(['<a href="#r-draft">Not reviewed yet</a>', '<span class="small">draft</span>',
                     ", ".join(date.fromisoformat(w).strftime("%-d %b") for w in draft["weeks"]),
                     score_badge(review_score(draft["weeks"], date.fromisoformat(UPDATED)), draft=True),
                     f'{dist_txt(sum(v["actual_km"] for v in draft["volume"]), "g", False)} / {dist_txt(sum(v["planned_km"] for v in draft["volume"]), "g", False)}',
                     f'{sum(v["actual_runs"] for v in draft["volume"])} / {sum(v["planned_runs"] for v in draft["volume"])}',
                     mix_cell(lb["share_pct"], lb["status"], lb["low_sample"]) if lb["share_pct"] else "–", v150_cell(draft["weeks"]), "–", "–"])
    for r in REVIEWS:
        km_p = sum(v["planned_km"] for v in r["volume"]); km_a = sum(v["actual_km"] for v in r["volume"])
        run_p = sum(v["planned_runs"] for v in r["volume"]); run_a = sum(v["actual_runs"] for v in r["volume"])
        lb = r.get("load_balance") or {}
        low = mix_cell({k: lb[k] for k, _, _ in BUCKETS}, lb["status"], lb.get("low_sample")) if lb else "–"
        fu = (newer[r["date"]] or {}).get("follow_up")
        fu_txt = f'{sum(1 for f in fu if f["status"] == "done")} of {len(fu)} done' if fu else '<span class="small">pending</span>'
        rows.append([f'<a href="#r-{r["date"]}">{fdate(r["date"], True)}</a>', escape(MODE_LABEL.get(r["mode"], r["mode"])),
                     ", ".join(date.fromisoformat(w).strftime("%-d %b") for w in r["weeks"]),
                     score_badge(review_score(r["weeks"], date.fromisoformat(r["date"]))),
                     f"{dist_txt(km_a, 'g', False)} / {dist_txt(km_p, 'g', False)}", f"{run_a} / {run_p}", low, v150_cell(r["weeks"]), len(r["changes"]), fu_txt])
    summary = hint_th(table(["Review", "Mode", "Week of", "Score", f"{DIST_U} (actual / plan)", "Runs", "Load mix", f"Pace @{REF_HR}", "Changes", "Watch items"], rows, num_cols=(4, 5, 8)), {
        "Score": ("score-legend", SCORE_TIP),
        "Load mix": ("summary-legend", "% of 28-day load: low / high aerobic / anaerobic; bold with ↑/↓ = outside the phase's band"),
        f"Pace @{REF_HR}": ("summary-legend", f"pace at {REF_HR} bpm at the end of the reviewed weeks, and the change since the week before; minus = faster")})
    cards = ""
    if draft:
        wks = " and ".join(date.fromisoformat(w).strftime("%-d %b") for w in draft["weeks"])
        head = review_head(draft["weeks"], draft["volume"], review_score(draft["weeks"], date.fromisoformat(UPDATED)), "not reviewed yet, so far", draft=True,
                           extra=' <span class="pill">in progress</span>', v150=v150_review(hist, draft["weeks"]))
        cards += (f'<div class="card review draft" id="r-draft" data-toc="{date.fromisoformat(draft["weeks"][-1]).strftime("%-d %b")} (draft)">'
                  f'{head}{obs_links(draft["weeks"])}{draft_body(draft)}</div>')
    for i, r in enumerate(REVIEWS):
        mode = "" if r["mode"] == "weekly" else f' <span class="pill">{escape(MODE_LABEL.get(r["mode"], r["mode"]))}</span>'
        sc = review_score(r["weeks"], date.fromisoformat(r["date"]))
        head = review_head(r["weeks"], r["volume"], sc, f'reviewed {fdate(r["date"])}', extra=mode, v150=v150_review(hist, r["weeks"]))
        body = obs_links(r["weeks"]) + review_body(r, newer[r["date"]], compact=i > 0)  # only the latest review stays fully open
        toc = date.fromisoformat(r["date"]).strftime("%-d %b")
        week = " and ".join(date.fromisoformat(w).strftime("%-d %b") for w in r["weeks"])
        cards += (f'<div class="card review" id="r-{r["date"]}" data-toc="{toc}">{head}{body}</div>' if i < 6 else
                  f'<div class="card review" id="r-{r["date"]}" data-toc="{toc}"><details class="fold"><summary>{score_badge(sc)} <b>Week of {week}</b> · '
                  f'{escape(r["verdict"])}</summary>{head}{body}</details></div>')
    obs_html = "".join(obs_card(o) for o in sorted(OBS, key=lambda o: o["date"], reverse=True))
    body = f"""
<h1>Training reviews</h1>
<p class="lede">One entry per <code>/sports-run-review</code> (data/reviews.json), newest first: how the weeks went against the plan, what was flagged,
what changed and why, what went onto the watch, and whether the things to watch actually happened (answered by the next review).
After them, the <b>observations</b> (data/observations.json): events worth remembering between reviews, such as illness, pain, HRV dips or a test.</p>
<h2>All reviews</h2>
{f'<div class="card">{summary}</div>' if rows else ''}
<h2>Reviews</h2>
{cards or '<p class="small">No reviews yet.</p>'}
<h2>Observations</h2>
<p class="sub">Events between reviews, newest first. Tell your agent about any pain as soon as it appears, even a small one: it is logged here and followed up at every review until it's gone.
An <i>illness</i> or <i>pain</i> tag gives that week full plan marks in the score; ? = unsure.
Click a group below to show only it; each card links back to its week's review, and each review lists its observations.</p>
<p class="small obs-legend" id="obs-filter">{" ".join(f'<button type="button" class="grp" data-g="{g}" aria-pressed="false" title="Show only these; click again for all">{" ".join(obs_pill(x) for x in tags)} {escape(name)}</button>' for g, name, tags in OBS_GROUPS)}</p>
{obs_html or '<p class="small">No observations yet.</p>'}
{READING_LEGEND}
"""
    return page("reviews.html", "Training reviews", "Log of every training review: planned vs actual, flags, plan changes and how they turned out.", body, {}, OBS_JS, UPDATED)
