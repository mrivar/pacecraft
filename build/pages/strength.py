"""strength.html: what the gym log shows: main lifts, consistency, balance, leg days, effort, sessions, reviews.
The routines are on plan.html → Gym (gym.py), the other sports on history.html (sports.py)."""

import re
import statistics as st
from collections import defaultdict
from datetime import date, timedelta
from html import escape

from config import BODYWEIGHT_KG, DAY_LOG_SOURCE

from .common import SPAN_MONTHS, SPAN_WEEKS, axis_start, month_label, month_starts, GYM_APP, section, PHASES, RUNS_AND, TEAM, team_txt, BREAKS_FROM, BREAK_CONTEXT, DIST_U, LB_PER_KG, LEG_ROUTINES, OTHER_SPORTS, RUNS, STRENGTH, STRENGTH_PLANS, STRENGTH_REVIEWS, UPDATED, WEIGHT_U, box, by_period, card, day, details, dist_txt, dur, fdate, ms, page, period_of, period_start, points, rich, slot, table, tiles, when_txt, win_panes, win_toggle, wt_txt
from .load import load_events, load_scale


# ══ strength.html ═══════════════════════════════════════════════════════════

FOCUS = [("legs", "Legs", "var(--s3)"), ("push", "Push", "var(--s1)"), ("pull", "Pull", "var(--s5)"), ("shoulders", "Shoulders", "var(--s2)"),
         ("core", "Core", "var(--s4)"), ("mixed", "Mixed", "var(--ink-3)")]
FOCUS_COL = {k: c for k, _, c in FOCUS}


def focus_label(x):
    """A Hevy session's focus as text; a mixed one says what it was made of: "Mixed (Legs B + Back)"."""
    lab = next((l for k, l, _ in FOCUS if k == x["focus"]), "Gym")
    return f'{lab} ({x["parts"]})' if x.get("parts") else lab


LEG_PATTERNS = [("squat", "Squat, leg press", "var(--s1)"), ("hinge", "Hinge (deadlift, RDL, hip thrust)", "var(--s5)"),
                ("single_leg", "Single-leg", "var(--s3)"), ("calf", "Calves", "var(--s4)"), ("leg_iso", "Machines", "var(--z1)"),
                ("plyo", "Jumps", "var(--s2)")]
MUSCLE_NAMES = {"quadriceps": "Quads", "hamstrings": "Hamstrings", "glutes": "Glutes", "calves": "Calves", "adductors": "Adductors",
                "abductors": "Abductors", "lower_back": "Lower back", "abdominals": "Abs", "chest": "Chest", "shoulders": "Shoulders",
                "triceps": "Triceps", "lats": "Lats", "upper_back": "Upper back", "biceps": "Biceps", "forearms": "Forearms",
                "traps": "Traps", "neck": "Neck", "cardio": "Cardio", "full_body": "Full body", "other": "Other"}
MUSCLE_REGION = {"quadriceps": "legs", "hamstrings": "legs", "glutes": "legs", "calves": "legs", "adductors": "legs", "abductors": "legs",
                 "lower_back": "core", "abdominals": "core", "chest": "push", "shoulders": "push", "triceps": "push",
                 "lats": "pull", "upper_back": "pull", "biceps": "pull", "forearms": "pull", "traps": "pull"}
POSTERIOR = ("hamstrings", "glutes", "lower_back")
E1RM_MAX_REPS = 12   # e1RM (Epley: kg × (1 + reps/30)) only from sets of at most this many reps; above it the estimate drifts
E1RM_ROUGH_MAX = 20  # a session with no set of ≤ E1RM_MAX_REPS still gets a point from sets up to this many reps, drawn hollow (rough) and left out of the table
LIFT_MIN_SESSIONS = 4
LIFTS_PER_REGION = 5  # movements per group in Main lifts
LIFT_RECENT_DAYS = 56  # a movement not done in this many days goes to the end of its group, dimmed
LIFT_NOT_MAIN = re.compile(r"fly|straight.?arm", re.I)  # isolation work that shares a compound pattern
BW_LIFTS = re.compile(r"pull.?up|chin.?up", re.I)  # bodyweight lifts in Main lifts (Hevy types reps_only / bodyweight_weighted)
LIFT_GROUPS = [("Legs", ("squat", "hinge", "single_leg")), ("Push", ("h_push",)), ("Pull", ("h_pull", "v_pull")), ("Shoulders", ("v_push",))]
MAIN_PATTERNS = ("squat", "hinge", "single_leg", "h_push", "v_push", "h_pull", "v_pull")
STRENGTH_REGION = {"plyo": "legs", "calf": "legs", "single_leg": "legs", "leg_iso": "legs", "hinge": "legs", "squat": "legs",
                   "v_push": "push", "h_push": "push", "delts": "push", "triceps": "push", "h_pull": "pull", "v_pull": "pull", "biceps": "pull"}  # = metrics.REGION
STRENGTH_BREAK = 21  # days without a Hevy session that count as a break
CLIMB_BREAK = 21     # days without climbing that count as a break
REST_MAX = 600       # s: a longer pause between two sets is a break (phone, moving gym), not a rest
SHORT_REST = 90      # s: rests under this are short for heavy compound sets (they want 2-3')
SESSION_CHARTS = 8   # latest watch sessions offered in the one-session chart
# What the data can't say: why a break happened (told by the athlete). Keyed by any date inside the break.
# Merging breaks (agreed 2026-11-13): a short return doesn't end a break. Two breaks are one when the return between them
# lasted ≤ BREAK_RETURN_DAYS days or ≤ BREAK_RETURN_N sessions; a short return followed by a gap of BREAK_TAIL+ days
# (under the break threshold) also stays in the break, so "back on" is the real return. Days = the whole span.
BREAK_RETURN_DAYS = 7
BREAK_RETURN_N = 2
BREAK_TAIL = 14


def merge_breaks(dates, end, min_days):
    """Breaks of min_days+ between sorted session dates (one entry per session), short returns merged in.
    → [(last session, back on or None, days, [session days inside])], oldest first."""
    ds = sorted(dates)
    gaps = [(i, (ds[i + 1] - ds[i]).days) for i in range(len(ds) - 1)]
    if ds and (end - ds[-1]).days >= BREAK_TAIL:
        gaps.append((len(ds) - 1, (end - ds[-1]).days))  # open: not back yet
    out, i = [], 0
    while i < len(gaps):
        if gaps[i][1] < min_days:
            i += 1
            continue
        j = i  # extend while the next gap of BREAK_TAIL+ days comes after a short return
        while True:
            k = next((k for k in range(j + 1, len(gaps)) if gaps[k][1] >= BREAK_TAIL), None)
            if k is None:
                break
            a, b = gaps[j][0] + 1, gaps[k][0]  # the return: sessions ds[a..b]
            if b - a + 1 <= BREAK_RETURN_N or (ds[b] - ds[a]).days <= BREAK_RETURN_DAYS:
                j = k
            else:
                break
        s, e = gaps[i][0], gaps[j][0] + 1
        back = ds[e] if e < len(ds) else None
        out.append((ds[s], back, ((back or end) - ds[s]).days, ds[s + 1:e]))
        i = j + 1
    return out


def inside_txt(inside):
    """'4 sessions in between: 19, 21 Jul · 5 Aug 2025' (sessions on the same day count once)."""
    days = sorted(set(inside))
    if not days:
        return ""
    parts, cur = [], []
    for d in days:
        if cur and (d.year, d.month) != (cur[-1].year, cur[-1].month):
            parts.append(", ".join(str(x.day) for x in cur) + cur[-1].strftime(" %b %Y"))
            cur = []
        cur.append(d)
    parts.append(", ".join(str(x.day) for x in cur) + cur[-1].strftime(" %b %Y"))
    n = len(days)
    return f"{n} session{'s' if n > 1 else ''} in between: " + " · ".join(parts)


def break_ctx(a, b, end):
    return next((t for k, t in BREAK_CONTEXT.items() if a < date.fromisoformat(k) < (b or end)), "")


def break_rows(brks, end, why=True):
    """Table rows, newest first: dates, days, and the sessions inside as a grey line under the dates."""
    rows = []
    for a, b, n, inside in reversed(brks):
        sub = f'<div class="bsub">{escape(inside_txt(inside))}</div>' if inside else ""
        row = [a.strftime("%-d %b %Y") + sub, b.strftime("%-d %b %Y") if b else "not yet", str(n)]
        rows.append(row + [escape(break_ctx(a, b, end)) or "–"] if why else row)
    return rows


def break_strip(rows, end, start=BREAKS_FROM):
    """Activity and breaks on one time axis, one row per sport: rows = [(name, colour, breaks from merge_breaks, first date with data)].
    Coloured = doing the sport, dashed outline = break (its short returns as coloured ticks), hatched = before the sport's data starts."""
    span = (end - start).days
    x = lambda d: max(0.0, min(100.0, (d - start).days / span * 100))
    html = []
    for name, col, brks, first in rows:
        bits, t0 = [], max(first or start, start)
        if first and first > start:
            bits.append(f'<div class="nod" style="left:0;width:{x(first):.2f}%" title="{escape(name)}: no data before {first.strftime("%-d %b %Y")}"></div>')
        cuts = sorted((max(a, t0), b or end) for a, b, n, _ in brks if (b or end) > t0)
        for a, b in [(t0, cuts[0][0] if cuts else end)] + [(cuts[i][1], cuts[i + 1][0] if i + 1 < len(cuts) else end) for i in range(len(cuts))]:
            if b > a:  # active stretch between two breaks
                bits.append(f'<div class="act" style="left:{x(a):.2f}%;width:{x(b) - x(a):.2f}%;background:{col}" '
                            f'title="{escape(name)} · active {a.strftime("%-d %b %Y")} → {b.strftime("%-d %b %Y") if b < end else "now"}"></div>')
        for a, b, n, inside in brks:
            if (b or end) <= t0:
                continue
            l, r = x(max(a, t0)), x(b or end)
            ttl = f"{name} · break {a.strftime('%-d %b %Y')} → {b.strftime('%-d %b %Y') if b else 'not yet'} · {n} days"
            ttl += (" · " + inside_txt(inside)) if inside else ""
            ttl += (" · " + break_ctx(a, b, end)) if name == "Gym" and break_ctx(a, b, end) else ""
            ticks = "".join(f'<i style="left:{(x(d) - l) / max(r - l, 0.01) * 100:.2f}%;background:{col}"></i>' for d in sorted(set(inside)) if d >= t0)
            bits.append(f'<div class="blk" style="left:{l:.2f}%;width:{max(r - l, 0.5):.2f}%" title="{escape(ttl)}">{ticks}</div>')
        html.append(f'<div class="bs-row"><span class="nm">{escape(name)}</span><div class="tr">{"".join(bits)}</div></div>')
    years = "".join(f'<span style="left:{x(date(y, 1, 1)):.2f}%">{y}</span>' for y in range(start.year + 1, end.year + 1))
    return (f'<div class="bstrip">{"".join(html)}<div class="bs-row bs-axis"><span></span><div class="tr">{years}</div></div>'
            f'<p class="bs-key"><span class="k act"></span> doing the sport <span class="k blk"></span> break ({STRENGTH_BREAK}+ days) '
            f'<span class="k tick"></span> short return <span class="k nod"></span> no data yet</p></div>')


# Rules of thumb for a runner who lifts (not lab numbers): what the balance ratios are compared with.
BALANCE_REF = {"pull_push": 1.0, "post_quad": 1.0, "single": 1 / 3, "calves": 3, "legs": 12}
HEAVY_REPS = 8  # leg-day sets of up to this many reps count as "heavy" in the leg-days table (the programme's main lifts are 4–6)


def leg_days():
    """What the gym log says of the plan's leg sessions (plan.json → leg_routines): the latest leg days and the heaviest set
    per session of the main leg lifts. (html, chart series); empty without leg routines or leg sessions."""
    legs = [x for x in STRENGTH if x["leg"]]
    if not LEG_ROUTINES or not legs:
        return "", []
    # lift history: heaviest working set per session for the weighted leg exercises done in 3+ sessions of the last 12 months
    hist = defaultdict(list)
    year_ago = (date.fromisoformat(UPDATED) - timedelta(days=365)).isoformat()
    for x in (x for x in legs if x["date"] >= year_ago):
        for e in x["leg_exercises"]:
            w = [(kg, reps) for kg, reps, _ in e["sets"] if kg and reps]
            if w:
                kg, reps = max(w)
                hist[e["name"]].append({"x": ms(x["date"]), "y": kg * LB_PER_KG, "title": x["date"], "label": f"{wt_txt(kg, 'g')} × {reps}"})
    lifts = sorted((n for n in hist if len(hist[n]) >= 3), key=lambda n: -len(hist[n]))[:5]
    colours = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)"]
    series = [{"name": n, "color": c, "points": hist[n], "dots": True, "r": 3.5} for n, c in zip(lifts, colours)]

    rows = []
    for x in legs[-8:][::-1]:
        weighted = [(kg, reps) for e in x["leg_exercises"] for kg, reps, _ in e["sets"] if kg and reps]
        heavy = sum(1 for _, reps in weighted if reps <= HEAVY_REPS)
        top = sorted(((e["name"], max((kg, reps) for kg, reps, _ in e["sets"] if kg and reps)) for e in x["leg_exercises"]
                      if any(kg and reps for kg, reps, _ in e["sets"])), key=lambda t: -t[1][0])[:3]
        rows.append([date.fromisoformat(x["date"]).strftime("%-d %b %Y"), escape(re.sub(r"^[^\w(]+", "", x["title"])),
                     "<br>".join(f"{escape(n)}: {wt_txt(kg, 'g')} × {r}" for n, (kg, r) in top) or "–",
                     x["leg_sets"], f"{heavy} of {len(weighted)}" if weighted else "–",
                     f"{st.median(r for _, r in weighted):.0f}" if weighted else "–"])
    since = date.fromisoformat(legs[0]["date"]).strftime("%b %Y")
    last = f', last on {date.fromisoformat(legs[-1]["date"]).strftime("%-d %b")}'
    html = f"""<h2 id="leg-days">Leg days</h2>
<p class="sub">The plan's leg sessions as you did them; the routines and the programme are on <a href="plan.html#leg-programme">Plan → Gym</a>.</p>
<div class="card"><h3>Your leg days ({GYM_APP})</h3><p class="desc">{len(legs)} leg sessions since {since}{last}. "Heavy" means the weight, not the effort: a weight you can only lift {HEAVY_REPS} times or fewer.
A set of 15 to failure is all-out but not heavy. The programme's main lifts are 4–6.</p>
{table(["Date", "Session", "Heaviest sets", "Leg sets", f"Sets ≤ {HEAVY_REPS} reps", "Median reps"], rows, num_cols=(3, 4, 5))}</div>
{card("c-leglifts", "Heaviest set per session", f"Last 12 months: leg lifts done in 3+ sessions, as logged in {GYM_APP} (dumbbell weights as the app records them). Hover for the reps.") if series else ""}"""
    return html, series


# Links from before the routines moved to plan.html (Gym tab) and the other sports to history.html: strength.html#plan, #legs,
# #r-<routine>, #plan-history, #other-sports, #climbing
OLD_LINKS_JS = r"""
(function(){const h=location.hash.slice(1);if(h==='plan')location.replace('plan.html#gym');
  else if(h==='legs'||h==='plan-history'||/^r-/.test(h))location.replace('plan.html#'+h);
  else if(h==='other-sports'||h==='climbing')location.replace('history.html#'+(h==='climbing'?'climbing':'all-sports'))})();
"""


def e1rm(kg, reps, max_reps=E1RM_MAX_REPS):
    return kg * (1 + reps / 30) if kg and reps and reps <= max_reps else None


def strength_window(days):
    end = date.fromisoformat(UPDATED)
    s0 = end - timedelta(days=days - 1) if days else date.fromisoformat(STRENGTH[0]["date"])
    return [x for x in STRENGTH if s0.isoformat() <= x["date"] <= end.isoformat()], max((end - s0).days + 1, 7) / 7


def balance(sessions, weeks):
    """Working sets per week by primary muscle and the balance ratios for one window."""
    mus, pat, reg = defaultdict(int), defaultdict(int), defaultdict(int)
    for x in sessions:
        for e in x["exercises"]:
            n = len(e["sets"])
            mus[e["muscle"] or "other"] += n
            pat[e["pattern"]] += n
        for k, v in x["regions"].items():
            reg[k] += v
    legs = sum(pat[k] for k, *_ in LEG_PATTERNS)
    knee_hip = sum(pat[k] for k in ("squat", "hinge", "single_leg"))
    quads = mus["quadriceps"]
    return {"muscles": {k: v / weeks for k, v in mus.items()}, "patterns": {k: v / weeks for k, v in pat.items()},
            "total": sum(mus.values()) / weeks, "sessions": len(sessions) / weeks,
            "pull_push": reg["pull"] / reg["push"] if reg["push"] else None,
            "post_quad": sum(mus[k] for k in POSTERIOR) / quads if quads else None,
            "single": pat["single_leg"] / knee_hip if knee_hip else None,
            "calves": pat["calf"] / weeks, "legs": legs / weeks, "core": reg["core"] / weeks}


def muscle_bars(b):
    rows = sorted(((k, v) for k, v in b["muscles"].items() if v >= 0.05), key=lambda kv: -kv[1])
    top = max((v for _, v in rows), default=1)
    out = "".join(f'<div class="bullet"><span class="nm">{MUSCLE_NAMES.get(k, k)}</span><div class="tr" title="{MUSCLE_NAMES.get(k, k)}: {v:.1f} working sets a week">'
                  f'<div class="bar" style="width:{v / top * 100:.1f}%;background:{FOCUS_COL.get(MUSCLE_REGION.get(k), "var(--ink-3)")}"></div></div>'
                  f'<span class="v">{v:.1f}</span></div>' for k, v in rows)
    return f'<div class="bullets">{out}</div>'


def strength_page():
    if not STRENGTH:
        return page("strength.html", "Strength", "Gym sessions.", "<h1>Strength</h1><p>No gym sessions yet.</p>", {}, "", UPDATED)
    end = date.fromisoformat(UPDATED)
    first = date.fromisoformat(STRENGTH[0]["date"])
    mon = lambda d: d - timedelta(days=d.weekday())

    # ── consistency: sessions per week by focus
    wk = defaultdict(lambda: defaultdict(int))
    for x in STRENGTH:
        wk[mon(date.fromisoformat(x["date"]))][x["focus"]] += 1
    weeks, m = [], axis_start(None, mon(first), end, weeks=SPAN_WEEKS)
    while m <= end:
        weeks.append(m)
        m += timedelta(days=7)
    cats = [{"key": w.isoformat(), "label": (w + timedelta(days=6)).strftime("%b %y") if any((w + timedelta(days=i)).day == 1 and ((w + timedelta(days=i)).month in (1, 4, 7, 10) or len(weeks) <= 26) for i in range(7)) else "",
             "title": "Week of " + w.strftime("%-d %b %Y")} for w in weeks]
    wseries = [{"name": lab, "color": col, "values": [wk[w].get(k, 0) for w in weeks]} for k, lab, col in FOCUS]

    ds = [date.fromisoformat(x["date"]) for x in STRENGTH]
    gaps = merge_breaks(ds, end, STRENGTH_BREAK)
    gap_rows = break_rows(gaps, end)

    def season_rows(mode):
        by = defaultdict(list)
        for x in STRENGTH:
            by[period_of(date.fromisoformat(x["date"]), mode)].append(x)
        rows = []
        for k in sorted(by):
            xs = by[k]
            s0 = max(period_start(k, mode), first)
            p_end = min(period_start(k, mode).replace(year=period_start(k, mode).year + 1) - timedelta(days=1), end)
            n_weeks = max((p_end - s0).days + 1, 7) / 7
            active = len({mon(date.fromisoformat(x["date"])) for x in xs})
            km = sum((r.get("distance") or 0) for r in RUNS if s0 <= day(r) <= p_end) / 1000
            dd = sorted({date.fromisoformat(x["date"]) for x in xs})
            longest = max([(b - a).days for a, b in zip(dd, dd[1:])] + [(p_end - dd[-1]).days], default=0)
            rows.append([k + (" (from " + s0.strftime("%-d %b") + ")" if s0 > period_start(k, mode) else "") + (" so far" if p_end == end else ""),
                         str(len(xs)), f"{len(xs) / n_weeks:.1f}", f"{min(active / n_weeks, 1) * 100:.0f}%",
                         f"{st.median(x['minutes'] for x in xs):.0f}", f"{st.median(x['sets'] for x in xs):.0f}",
                         str(sum(1 for x in xs if x["leg"])), str(longest), dist_txt(km / n_weeks, ".0f", False)])
        return table([mode.capitalize(), "Sessions", "Per week", "Weeks with a session", "Median min", "Median sets", "Leg sessions",
                      "Longest gap (days)", f"Run {DIST_U}/week"], rows, num_cols=range(1, 9))

    # ── balance per window
    wins = [("12w", "12 weeks", 84), ("season", "This season", (end - period_start(period_of(end, "season"), "season")).days + 1), ("all", "Since " + first.strftime("%b %Y"), 0)]
    bal = {v: balance(*strength_window(d)) for v, _, d in wins}

    def ratio_cell(v, ref, fmt="{:.2f}", higher=True):
        if v is None:
            return "–"
        ok = v >= ref if higher else v <= ref
        return f'<span class="st {"good" if ok else "warn"}">{fmt.format(v)}</span>'
    ratio_rows = [
        ["Pull : push sets", "≥ 1.0", "Rows and pull-ups at least match presses; face pulls and rear-delt flyes count as pull. Shoulder health.", "pull_push", "{:.2f}"],
        ["Posterior : quads", "≥ 1.0", "Hamstring + glute + lower-back sets vs quad sets. Hamstrings and glutes drive running and take the strain injuries.", "post_quad", "{:.2f}"],
        ["Single-leg share", "≥ 33%", "Of squat, hinge and single-leg sets. Running is on one leg at a time.", "single", "{:.0%}"],
        ["Calf sets / week", "≥ 3", "Calves and soleus carry several times body weight every stride.", "calves", "{:.1f}"],
        ["Leg sets / week", "≥ 12", "The plan's A + B sessions come to ~15–20 a week.", "legs", "{:.1f}"],
    ]
    bal_tables = {v: table(["", "Now", "Aim", "Why"], [[n, ratio_cell(bal[v][key], BALANCE_REF[key], fmt), aim, why] for n, aim, why, key, fmt in ratio_rows], num_cols=(1,))
                  for v, *_ in wins}
    bal_panes = [(v, lab, f'<div class="grid two"><div>{muscle_bars(bal[v])}<p class="small">Working sets a week by primary muscle ({GYM_APP}\'s, else from the exercise name); colour = legs / push / pull / core. '
                          f'{bal[v]["total"]:.0f} sets and {bal[v]["sessions"]:.1f} sessions a week.</p></div><div>{bal_tables[v]}</div></div>') for v, lab, _ in wins]

    # leg patterns per month
    months = month_starts(axis_start(None, first, end, months=SPAN_MONTHS), end)
    lp = defaultdict(lambda: defaultdict(int))
    for x in STRENGTH:
        for e in x["exercises"]:
            lp[x["date"][:7]][e["pattern"]] += len(e["sets"])
    mcats = [{"key": m_.isoformat(), "label": month_label(m_, months, quarters=True), "title": m_.strftime("%B %Y")} for m_ in months]
    pseries = [{"name": lab, "color": col, "values": [lp[m_.strftime("%Y-%m")].get(k, 0) for m_ in months]} for k, lab, col in LEG_PATTERNS]

    # ── main lifts: best e1RM per session
    hist = defaultdict(list)
    for x in STRENGTH:
        for e in x["exercises"]:
            # bodyweight lifts need the body weight (config.json → body_weight_kg); without it they get no estimate
            bw = BODYWEIGHT_KG and BW_LIFTS.search(e["name"]) and e["type"] in ("reps_only", "bodyweight_weighted")
            if e["type"] != "weight_reps" and not bw:
                continue
            load = (lambda kg: BODYWEIGHT_KG + (kg or 0)) if bw else (lambda kg: kg)
            best = max(((e1rm(load(kg), r), kg, r) for kg, r, _, _ in e["sets"] if e1rm(load(kg), r)), default=None)
            rough = not best
            if rough:  # only high-rep sets: a rough point, drawn hollow
                best = max(((e1rm(load(kg), r, E1RM_ROUGH_MAX), kg, r) for kg, r, _, _ in e["sets"] if e1rm(load(kg), r, E1RM_ROUGH_MAX)), default=None)
            if best:
                hist[e["name"]].append({"hollow": True, "rough": True} if rough else {})
                hist[e["name"]][-1].update({"x": ms(x["date"]), "y": round(best[0] * LB_PER_KG, 1), "title": date.fromisoformat(x["date"]).strftime("%-d %b %Y"),
                                        "sub": re.sub(r"^[^\w(]+", "", x["title"]),
                                        "label": (f"BW + {wt_txt(best[1], 'g')} × {best[2]}" if best[1] else f"BW × {best[2]}") if bw else f"{wt_txt(best[1], 'g')} × {best[2]}",
                                        "d": x["date"]})
                if rough:
                    hist[e["name"]][-1]["label"] += f" (rough: all sets over {E1RM_MAX_REPS} reps)"
    # one entry per movement (equipment variants together, e.g. a move from dumbbells to barbells), grouped like the plan's days;
    # in each group, movements done in the last LIFT_RECENT_DAYS first (most sessions first), then the rest by when they were last done
    meta = {e["name"]: (e["pattern"], e["muscle"]) for x in STRENGTH for e in x["exercises"]}
    movements = defaultdict(list)
    for n in hist:
        pat, mus = meta[n]
        grp = next((g for g, pats in LIFT_GROUPS if pat in pats), None)
        if grp and not LIFT_NOT_MAIN.search(n) and not (grp in ("Push", "Pull") and mus == "shoulders"):  # face pulls, rear-delt flyes: accessories
            movements[(grp, re.sub(r"\s*\((Barbell|Dumbbell|Machine|Cable|Smith Machine|Weighted)\)", "", n))].append(n)
    recent_cut = (end - timedelta(days=LIFT_RECENT_DAYS)).isoformat()
    lifts = []  # [{group, name, variants: [exercise names, latest first], last, recent, n}]
    for grp, _ in LIFT_GROUPS:
        ms_ = []
        for (g, mv), names in movements.items():
            if g != grp or sum(len(hist[n]) for n in names) < LIFT_MIN_SESSIONS:
                continue
            last = max(hist[n][-1]["d"] for n in names)
            ms_.append({"group": grp, "name": mv, "variants": sorted(names, key=lambda n: hist[n][-1]["d"], reverse=True),
                        "last": last, "recent": last >= recent_cut, "n": sum(len(hist[n]) for n in names)})
        recent = sorted((m for m in ms_ if m["recent"]), key=lambda m: -m["n"])
        older = sorted((m for m in ms_ if not m["recent"]), key=lambda m: m["last"], reverse=True)
        lifts += (recent + older)[:LIFTS_PER_REGION]
    lift_rows = []
    six_ago = (end - timedelta(days=182)).isoformat()
    for grp, _ in LIFT_GROUPS:
        ms_ = [m for m in lifts if m["group"] == grp]
        if not ms_:
            continue
        lift_rows.append([f"<b>{grp}</b>", "", "", "", "", ""])
        for m in ms_:
            for n in m["variants"]:
                h = [p for p in hist[n] if not p.get("rough")]  # the table only uses the solid points
                if not h:
                    lift_rows.append([escape(n), str(len(hist[n])), "–", "–", "–", "–"])
                    continue
                b = max(h, key=lambda p: p["y"])
                before = [p for p in h if p["d"] <= six_ago]
                name = escape(n) if h[-1]["d"] >= recent_cut else f'<span class="small" title="not done in the last {LIFT_RECENT_DAYS // 7} weeks">{escape(n)}</span>'
                lift_rows.append([name, str(len(h)), f'{b["y"]:.0f} <span class="small">{b["title"]}</span>',
                                  f'{h[-1]["y"]:.0f} <span class="small">{h[-1]["title"]}</span>', f'{(h[-1]["y"] / b["y"] - 1) * 100:+.0f}%',
                                  f'{(h[-1]["y"] / before[-1]["y"] - 1) * 100:+.0f}%' if before else "–"])

    # ── heart rate: the watch's set-by-set data (COROS FIT) and the session load
    with_hr = [x for x in STRENGTH if x.get("hr")]
    timed = [x for x in STRENGTH if x.get("watch")]
    hr0 = date.fromisoformat(with_hr[0]["date"]) if with_hr else end
    scale = load_scale(load_events())
    w0 = date.fromisoformat(timed[0]["date"]) if timed else end
    easy_loads = [sum(r["load_split"]) * scale for r in RUNS if r["type"] in ("easy",) and r.get("load_split") and day(r) >= w0]
    gload = [{"name": lab, "color": col, "line": False, "dots": True, "r": 4,
              "points": [{"x": ms(x["date"]), "y": round(x["watch"]["load"] * scale), "title": re.sub(r"^[^\w(]+", "", x["title"]),
                          "sub": f'{when_txt(x["date"])} · {x["minutes"]}\' in {GYM_APP}', "label": "load",
                          "extra": [{"value": f'{x["hr"]["avg"]} bpm', "label": "average HR"}]}
                         for x in timed if x["focus"] == k]} for k, lab, col in FOCUS]
    gload = [s_ for s_ in gload if s_["points"]]
    # rest and effort by movement, from the sets paired with Hevy's
    groups = [("Legs: squat, hinge, single-leg", {"squat", "hinge", "single_leg"}), ("Calves, leg machines", {"calf", "leg_iso"}),
              ("Presses", {"h_push", "v_push"}), ("Pulls", {"h_pull", "v_pull"}), ("Arms, shoulder isolation", {"delts", "biceps", "triceps"}),
              ("Core", {"core"})]
    mv_rows = []
    for lab, pats in groups:
        ws = [w for x in timed for e in x["exercises"] if e["pattern"] in pats for w in e.get("watch", []) if w]
        rests = [w[1] for w in ws if w[1] is not None and w[1] <= REST_MAX]
        pk, drop = [w[2] for w in ws if w[2]], [w[3] for w in ws if w[3] is not None]
        if ws:
            mv_rows.append([lab, str(len(ws)), f"{st.median(w[0] for w in ws):.0f}\"", dur(st.median(rests)) if rests else "–",
                            f"{sum(1 for r in rests if r < SHORT_REST) / len(rests) * 100:.0f}%" if rests else "–",
                            f"{st.median(pk):.0f}" if pk else "–", f"{st.median(drop):.0f}" if drop else "–"])
    n_paired = sum(1 for x in timed if x["watch"]["aligned"])
    n_inferred = sum(x["watch"].get("inferred", 0) for x in timed)
    n_untimed = sum(1 for x in timed for e in x["exercises"] for w in e.get("watch", []) if w is None)
    extra_rows = [[date.fromisoformat(x["date"]).strftime("%a %-d %b %Y"), escape(re.sub(r"^[^\w(]+", "", x["title"])), escape(xx["after"]),
                   (wt_txt(xx["kg"], "g") if xx["kg"] else "–") + (f' × {xx["reps"]}' if xx["reps"] else ""), f'{xx["t"] // 60}\''
                   ] for x in reversed(timed) for xx in x["watch"].get("extra", [])]
    focus_rows = []
    for k, lab, _ in FOCUS:
        xs = [x for x in timed if x["focus"] == k]
        if xs:
            focus_rows.append([lab, str(len(xs)), f'{st.median(x["hr"]["avg"] for x in xs):.0f}', f'{st.median(x["watch"]["hr_max"] for x in xs):.0f}',
                               f'{st.median(x["watch"]["load"] * scale for x in xs):.0f}',
                               dur(st.median(x["watch"]["rest_median"] for x in xs if x["watch"]["rest_median"]))])
    # one session at a time: HR with the sets shaded
    sess = []
    for x in timed[-SESSION_CHARTS:][::-1]:
        spans = x["watch"]["spans"]  # [start, end, exercise, inferred]
        bands = [{"x0": a_ / 60, "x1": b_ / 60} for a_, b_, *_ in spans]

        def at(t):  # what was going on at second t: the set's exercise (inferred = from an HR spike, not pressed on the watch)
            k = next((j for j, sp in enumerate(spans) if sp[0] <= t <= sp[1] + 5), None)
            if k is None:
                return "rest"
            nm = re.sub(r" \(.*\)", "", spans[k][2]) if len(spans[k]) > 2 and spans[k][2] else f"set {k + 1}"
            return nm + (" (from HR, not pressed on the watch)" if len(spans[k]) > 3 and spans[k][3] else "")
        sess.append({"label": date.fromisoformat(x["date"]).strftime("%a %-d %b") + " · " + (x.get("parts") or x["focus"]), "bands": bands,
                     "points": [{"x": i / 6, "y": h, "title": f"{i // 6}:{i % 6}0 · {at(i * 10)}"} for i, h in enumerate(x["watch"]["hr10"]) if h]})
    n_sets = sum(x["sets"] for x in STRENGTH)
    n_rpe = sum(x["rpe_sets"] for x in STRENGTH)


    # ── climbing days (logged + watch recordings, one per day): their breaks, next to the gym's (the sessions are on history.html)
    climbs = sorted({date.fromisoformat(a["date"]) for a in OTHER_SPORTS if a["sport"] == "climbing"})
    c_gaps = merge_breaks(climbs, end, CLIMB_BREAK)
    c_gap_rows = break_rows(c_gaps, end, why=False)
    r_days = [day(r) for r in RUNS]
    strip = break_strip([("Running", "var(--s1)", merge_breaks(r_days, end, STRENGTH_BREAK), None),
                         ("Gym", "var(--s2)", gaps, first),
                         *([("Climbing", "var(--s3)", c_gaps, climbs[0])] if climbs else [])], end)

    rpe_box = box("tip", "Log reps in reserve", f"<p>{n_rpe} of {n_sets} working sets have an RPE in {GYM_APP}. Log it on the <b>last set of each exercise</b>: RPE 10 = 0 reps left (failure), 9 = 1, 8 = 2, 7 = 3. "
                     "A last set at RPE 10 is fine on chest and back; on the leg programme's main lifts it should read 8 (2 in reserve). Once logged, effort × minutes can go into the training load next to " + RUNS_AND.lower() + ".</p>")

    # ── session log
    def log_row(x):
        ex = []
        for e in x["exercises"]:
            w = [(kg, r) for kg, r, _, _ in e["sets"] if kg and r]
            top = max(w) if w else None
            ex.append(escape(e["name"]) + (f' <span class="small">{top[0]:g}×{top[1]}</span>' if top else f' <span class="small">{len(e["sets"])}×</span>'))
        return [date.fromisoformat(x["date"]).strftime("%a %-d %b %Y"), escape(re.sub(r"^[^\w(]+", "", x["title"])),
                f'<span class="legend"><span><i class="sq" style="flex:none;background:{FOCUS_COL[x["focus"]]}"></i>{escape(focus_label(x)) if x.get("parts") else x["focus"]}</span></span>'
                + (f' <span class="small" title="Named for {x["focus"]}, but only {x["focus_share"]:.0%} of the sets were {x["focus"]}">⚠ {x["focus_share"]:.0%}</span>'
                   if x.get("focus_share") is not None and x["focus_share"] < 0.5 else ""),
                str(x["minutes"]), str(x["sets"]), str(x["hr"]["avg"]) if x.get("hr") else "–", " · ".join(ex)]
    log_head = ["Date", "Session", "Focus", "Min", "Sets", "Avg HR", "Exercises (heaviest set, kg × reps)"]
    rows_all = [log_row(x) for x in reversed(STRENGTH)]

    b12 = bal["12w"]
    last_leg = next((x for x in reversed(STRENGTH) if x["leg"]), None)
    yr = strength_window(365)
    focus_note = "; ".join(f"{lab.lower()} {sum(1 for x in STRENGTH if x['focus'] == k)}" for k, lab, _ in FOCUS)
    legs_html, leg_lifts = leg_days()
    data = {"legLifts": leg_lifts, "weeks": {"cats": cats, "series": wseries}, "patterns": {"cats": mcats, "series": pseries},
            "lifts": [{"group": m["group"], "name": m["name"], "recent": m["recent"], "last": date.fromisoformat(m["last"]).strftime("%-d %b %Y"), "variants": [{"name": n, "points": hist[n]} for n in m["variants"]]} for m in lifts], "gload": gload, "sess": sess,
            "easyLoad": round(st.median(easy_loads)) if easy_loads else None}
    body = f"""
<h1>Strength</h1>
<p class="lede">Every {GYM_APP} session since {first.strftime("%-d %b %Y")} ({len(STRENGTH)} sessions), with the watch's heart rate where a recording overlaps it
({len(with_hr)} sessions, from {hr0.strftime("%b %Y")}).{slot("strength.html", "progress-lede")}
{'The routines, legs included, and the leg programme are on <a href="plan.html#gym">Plan → Gym</a>.' if STRENGTH_PLANS or LEG_ROUTINES else ""}</p>
{tiles([
    ("Sessions, last 4 weeks", f"{len(strength_window(28)[0])}", f"{len(yr[0]) / yr[1]:.1f}/week over the last 12 months"),
    ("Working sets / week", f"{balance(*strength_window(28))['total']:.0f}", "last 4 weeks"),
    ("Posterior : quads", f"{b12['post_quad']:.2f}" if b12["post_quad"] is not None else "–", "last 12 weeks · aim ≥ 1"),
    ("Pull : push", f"{b12['pull_push']:.2f}" if b12["pull_push"] is not None else "–", "last 12 weeks · aim ≥ 1"),
    ("Last leg session", date.fromisoformat(last_leg["date"]).strftime("%-d %b") if last_leg else "–",
     (lambda n: "today" if n == 0 else "yesterday" if n == 1 else f"{n} days ago")((end - date.fromisoformat(last_leg['date'])).days) if last_leg else ""),
])}
{strength_reviews_html()}
<h2>Main lifts</h2>
{card("c-lifts", "Estimated 1-rep max", f"Best set of each session, as {WEIGHT_U} × (1 + reps / 30) (<a href='#sources'>Epley formula</a>) from sets of {E1RM_MAX_REPS} reps or fewer; a session with only higher-rep sets (up to {E1RM_ROUGH_MAX}) is a hollow point, a rough estimate that the table leaves out. Dumbbell weights as {GYM_APP} logs them. {f"Pull-ups count your body weight ({wt_txt(BODYWEIGHT_KG)}, COROS profile) plus any added kg, so bodyweight and weighted sets compare directly. " if BODYWEIGHT_KG else "Pull-ups and dips need your body weight (config.json → body_weight_kg) to be estimated. "}A movement done with dumbbells and with a barbell shows both as separate lines: a barbell usually reads ~10–20% higher for the same strength (it is more stable), so a step where you switched is the equipment, not progress. Grouped like the plan’s days; in each group, movements done in the last {LIFT_RECENT_DAYS // 7} weeks come first (most sessions first), then older ones, dimmed. Movements done in {LIFT_MIN_SESSIONS}+ sessions; pick one above the chart.")}
<div class="card"><h3>Summary</h3>{details("Best, latest and 6 months ago per lift", table(["Lift", "Sessions", f"Best e1RM ({WEIGHT_U})", "Latest", "Latest vs best", "vs 6 months ago"], lift_rows, num_cols=(1, 2, 3, 4, 5)))}</div>
<h2>Consistency</h2>
{card("c-weeks", "Sessions per week", f"Coloured by the session's focus: the routine's name when it names one area (Chest Day = push, Back Day = pull, Leg Day, Shoulder Day, Abs = core); mixed when it names two (Chest+Legs, Push+Pull), unless one region has at least 80% of the sets. With no area in the name, from the sets: core when at least half are core; else, leaving core, cardio, handstand holds and rotator-cuff sets out, shoulders when at least half are shoulder exercises (press, raises, rear-delt flyes), else the region (legs, push, pull) with at least half (a tie is mixed), else mixed. In the session log, ⚠ marks a named day where under half the sets matched its name. All time: {focus_note}.")}
<div class="card"><h3>Per season</h3><p class="desc">Per week counts every week of the season up to today (or from the first gym session). Run {DIST_U}/week for context.</p>
{by_period(season_rows)}</div>
<div class="card"><h3>Breaks of {STRENGTH_BREAK}+ days</h3><p class="desc">Running, gym{" and climbing" if climbs else ""} on one time axis since {BREAKS_FROM.strftime("%b %Y")}. A short return doesn't end a break:
two breaks count as one when the return between them lasted {BREAK_RETURN_DAYS} days or less, or {BREAK_RETURN_N} sessions or fewer, and a short return followed by {BREAK_TAIL}+ more days off stays in the break too.
Coloured = doing the sport, dashed = a break, ticks inside it = the short returns. Days = the whole span. Hover for details; running breaks with the {DIST_U} before and after are on <a href="history.html">History</a>.</p>
{strip}
<div style="margin-top:14px"><h4>Gym</h4><p class="desc">Between two gym sessions.{slot("strength.html", "gym-breaks-desc")}</p>
{table(["Last session", "Back on", "Days", "Why"], gap_rows, num_cols=(2,)) if gap_rows else f'<p class="small">No break of {STRENGTH_BREAK}+ days since your first session ({first.strftime("%-d %b %Y")}).</p>'}</div>
{f"""<div style="margin-top:14px"><h4>Climbing</h4><p class="desc">Between two climbing days ({DAY_LOG_SOURCE} or the watch).</p>
{table(["Last session", "Back on", "Days"], c_gap_rows, num_cols=(2,)) if c_gap_rows else f'<p class="small">No break of {CLIMB_BREAK}+ days since your first climb ({climbs[0].strftime("%-d %b %Y")}).</p>'}</div>""" if climbs else ""}</div>
<h2>Balance</h2>
<p class="sub">Injury-proofing first: the ratios below are rules of thumb for a runner who lifts, not lab norms. Green = at or past the aim.</p>
<div class="card"><div id="w-bal"></div>{win_panes("bal", bal_panes)}</div>
{card("c-patterns", "Leg work by movement, per month", "Working sets. Hinge and single-leg work build the hamstrings, glutes and hip control that running needs; squats and leg presses mostly the quads.")}
{legs_html}
<h2 id="effort">{"Effort and heart rate" if timed else "Effort"}</h2>
{section("strength.html", f"""{card("c-sess", "One session, set by set", f"Heart rate from the watch; shaded = a set. Hover for the exercise. Watch sets are paired with {GYM_APP}'s in order, or by reps and weight when the counts differ; "
      f"a set not pressed on the watch is placed at the heart-rate spike where it should be ({n_inferred} so far); {n_untimed} {GYM_APP} sets had no clear spike and stay untimed. Pick a session above the chart.")}
{f'''<div class="card"><h3>Probably missing in {GYM_APP}</h3><p class="desc">Sets the watch recorded that no {GYM_APP} set matches (by order, reps and weight). Watch weights and reps are as typed or counted on the watch, so treat these as hints.</p>
{table(["Date", "Session", "After", "Watch says", "Minute"], extra_rows, num_cols=(4,))}</div>''' if extra_rows else ""}
<div class="card"><h3>Rest and effort by movement</h3><p class="desc">Sets paired with {GYM_APP} since {w0.strftime("%b %Y")}. Rest = until the next set started (pauses over {REST_MAX // 60}' left out).
Peak HR = highest in the set and the {20} s after it; drop = how far HR fell in the first minute of rest. For strength, heavy compound sets want 2–3' of rest; under {SHORT_REST} s suits accessories.</p>
{table(["Movement", "Sets", "Set time", "Median rest", f"Rests < {SHORT_REST} s", "Peak HR", "HR drop 1'"], mv_rows, num_cols=(1, 2, 3, 4, 5, 6))}</div>
{card("c-gload", "Load per gym session", f"From heart rate, the same way as runs{' and ' + team_txt(sep=' and ') if TEAM else ''}, in COROS units. For scale, an easy run since {w0.strftime('%b %Y')}: {data['easyLoad'] or '–'}. Heart rate misses most of what lifting costs the muscles, so this is the floor of a session's cost, not the whole of it.")}
<div class="grid two">
<div class="card"><h3>By focus</h3>{table(["Focus", "Sessions", "Avg HR", "Max HR", "Load", "Median rest"], focus_rows, num_cols=(1, 2, 3, 4, 5))}</div>
{rpe_box}
</div>""", bool(timed), "Heart rate, rest and load per session", "when your watch records your gym sessions (strength mode)", tag="watch")}
{"" if timed else rpe_box}
<h2>Sessions</h2>
<div class="card"><h3>Latest 15</h3>{table(log_head, rows_all[:15], num_cols=(3, 4, 5))}
{details(f"All {len(rows_all)} sessions", table(log_head, rows_all[15:], num_cols=(3, 4, 5)))}</div>
"""
    script = OLD_LINKS_JS + win_toggle("bal", bal_panes) + r"""
if(DATA.legLifts.length)lineChart($('#c-leglifts'),{height:240,x:{type:'time'},y:{fmt:'int',title:'kg'},series:DATA.legLifts,crosshair:true});
barChart($('#c-weeks'),{height:220,cats:DATA.weeks.cats,series:DATA.weeks.series,y:{fmt:'int'},total:true});
barChart($('#c-patterns'),{height:220,cats:DATA.patterns.cats,series:DATA.patterns.series,y:{fmt:'int'},total:true});
const liftBox=$('#c-lifts');const VCOL=n=>/Barbell/.test(n)?'var(--s1)':/Dumbbell/.test(n)?'var(--s2)':/Weighted/.test(n)?'var(--s4)':'var(--s5)';
const drawLift=i=>{const L=DATA.lifts[i];fresh(liftBox,h=>lineChart(h,{height:250,x:{type:'time'},y:{fmt:'num',title:'kg'},
  series:L.variants.map(v=>({name:v.name,color:VCOL(v.name),points:v.points,dots:true,r:3.5}))}))};
if(DATA.lifts.length){const pk=document.createElement('div');pk.className='liftpick';let row=null,g=null;
  DATA.lifts.forEach((l,i)=>{if(l.group!==g){g=l.group;row=document.createElement('div');row.className='toggle wrap';
      const lb=document.createElement('span');lb.className='lg';lb.textContent=g;row.appendChild(lb);pk.appendChild(row)}
    const b=document.createElement('button');b.textContent=l.name;if(!l.recent){b.classList.add('old');b.title='last done '+l.last}if(i===0)b.classList.add('on');
    b.onclick=()=>{pk.querySelectorAll('button').forEach(x=>x.classList.remove('on'));b.classList.add('on');drawLift(i)};row.appendChild(b)});
  liftBox.before(pk);drawLift(0)}
const sessBox=$('#c-sess');const drawSess=i=>{const S=DATA.sess[i];fresh(sessBox,h=>lineChart(h,{height:260,x:{type:'num',fmt:'int'},y:{fmt:'bpm',title:'bpm'},
  bands:S.bands,series:[{name:'HR',color:'var(--s6)',points:S.points,width:1.5}],legend:false,crosshair:true}))};
if(DATA.sess.length){toggle(sessBox,DATA.sess.map((s,i)=>({label:s.label,value:i,on:i===0})),drawSess);sessBox.previousElementSibling.classList.add('wrap');drawSess(0)}
if(DATA.gload.length)lineChart($('#c-gload'),{height:240,x:{type:'time'},y:{fmt:'int',title:'load',min:0},series:DATA.gload,
  hlines:DATA.easyLoad?[{y:DATA.easyLoad,text:'easy run '+DATA.easyLoad}]:[]});
"""
    return page("strength.html", "Strength", "Gym sessions: consistency, muscle balance, main lifts and heart rate.", body, data, script, UPDATED,
                periods=True)


def strength_review_body(r):
    """One /sports-strength-review entry: verdict, numbers vs the last review, went well / watch out, changes, Hevy, watch items."""
    sec = lambda title, inner: f"<h4>{title}</h4>{inner}" if inner else ""
    li = lambda xs: f'<ul class="small">{"".join(f"<li>{rich(x)}</li>" for x in xs)}</ul>' if xs else ""
    fu = r.get("follow_up") or []
    return (f'<p><b>{rich(r["verdict"])}</b></p>'
            + (table(["", "Now", "Last review"], [[escape(a), escape(str(b)), escape(str(c))] for a, b, c in r["numbers"]], num_cols=(1, 2)) if r.get("numbers") else "")
            + sec("Went well", points(r.get("wins") or [], "good") if r.get("wins") else "")
            + sec("Watch out", points(r.get("flags") or [], "warn") if r.get("flags") else "")
            + sec("Plan changes", li(r.get("changes")))
            + sec(f"{GYM_APP} routines", li(r.get("hevy")))
            + sec("What to watch", li(r.get("watch_next")))
            + sec("Last review's watch items", li([f'**{x["item"]}**: {x["outcome"]}' for x in fu])))


def next_block_end():
    """(block name, its last day) of the running plan's block under way or next, or None: when the next strength review is due."""
    today = date.fromisoformat(UPDATED)
    for b in PHASES.blocks():
        last = date.fromisoformat(b.weeks[-1]["start"]) + timedelta(days=6)
        if last >= today:
            return b.name, last
    return None


def strength_reviews_html():
    """Reviews on strength.html: the latest open, older ones folded; a note until the first one exists."""
    if not STRENGTH_REVIEWS:
        nxt = next_block_end()
        when = (f'One runs at the end of each running block (next: end of the {escape(nxt[0])}, {nxt[1].strftime("%-d %b %Y")}) or when asked'
                if nxt else "One runs when asked, and at the end of each running block once there's a plan")
        return f'<h2 id="reviews">Reviews</h2><div class="card"><p class="desc">No strength review yet. {when}, with <code>/sports-strength-review</code>.</p></div>'

    span = lambda r: f'{fdate(r["window"]["from"])} – {fdate(r["window"]["to"], True)}'
    latest, older = STRENGTH_REVIEWS[0], STRENGTH_REVIEWS[1:]
    return (f'<h2 id="reviews">Reviews</h2><div class="card" data-toc="Review {fdate(latest["date"])}"><h3>{fdate(latest["date"], True)} '
            f'<span class="small">{span(latest)}</span></h3>{strength_review_body(latest)}</div>'
            + "".join(f'<div class="card">{details(f"""{fdate(r["date"], True)} · {r["verdict"][:80]}""", strength_review_body(r))}</div>' for r in older))
