"""strength.html: Hevy sessions, plan, routines, main lifts, balance, breaks, other sports."""

import re
import statistics as st
from collections import defaultdict
from datetime import date, timedelta
from html import escape

from config import BODYWEIGHT_KG, DAY_LOG_SOURCE
from metrics import ATTEMPT_RISE, ATTEMPT_SMOOTH, DAY_LOG_SPORTS

from . import common
from .common import TEAM, team_txt, BREAKS_FROM, BREAK_CONTEXT, DIST_U, LB_PER_KG, LEG_ROUTINES, OTHER, OTHER_SPORTS, RUNS, STRENGTH, STRENGTH_ORDER, STRENGTH_PLANS, STRENGTH_REVIEWS, UPDATED, WEIGHT_U, box, by_period, card, day, details, dist_txt, dur, fdate, ms, page, period_of, period_start, plugin_result, plugin_routine, points, rich, slot, sources_html, table, tiles, when_txt, win_panes, win_toggle, wt_txt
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
# The strength plan, one entry per version (newest last; never edit an old one, add a new one). Exercise names as in Hevy;
# routines: (name, when, [(exercise, sets × reps, note)]). Leg routines live on plan.html and in Hevy, so they're only referenced.
# 2026-11-14: same plan plus a standalone core day (the athlete's wish: kept apart from push / pull / shoulders / legs).

def routine_rules(rules, ex_names, short):
    """The plan's rules that concern one routine, shown folded under it (all of them stay in the Rules box too)."""
    hand = short == "Handstand" or any(n.startswith("Handstand") for n in ex_names)
    tests = [(r"^<b>Handstand( progression|:)", hand),
             (r"^<b>Shoulder and wrist warning", hand or short in ("Push", "Pull", "Shoulders")),
             (r"^<b>Arms", short in ("Push", "Pull")),
             (r"^<b>Core:", short.startswith("Core"))]  # the general ones (reps, adding weight, rest, RPE) stay in the Rules box only
    return [r for r in rules if any(ok and re.search(pat, r) for pat, ok in tests)]


def strength_plan_html(p):
    """The current strength plan, phone first: a row of buttons (always the same order, Push first) picks one routine,
    legs A / B included in the same format; under it the week and all the rules, and the plan history folded."""
    ul = lambda items: "<ul>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>"
    prio = " &gt; ".join(f"<b>{escape(x)}</b>" if i == 0 else escape(x) for i, x in enumerate(p["priorities"]))
    why = {e: (a, g) for _, rows in p.get("why", []) for e, a, g in rows}
    items = [{"key": re.sub(r"[^a-z0-9]+", "-", name.split(" · ")[0].lower()).strip("-"), "short": name.split(" · ")[0],
              "name": name, "when": when, "ex": ex, "intro": "", "after": ""} for name, when, ex in p["routines"]] + LEG_ROUTINES
    order = STRENGTH_ORDER  # strength_plans.json → order: the athlete's order of the routine buttons
    items.sort(key=lambda r: order.index(r["key"]) if r["key"] in order else len(order))
    cards = []
    for i, r in enumerate(items):
        names = [e for e, _, _ in r["ex"]]
        extra = ""
        rr = routine_rules(p["rules"], names, r["short"])
        if rr:
            extra += f'<details class="rr"><summary>Rules for this session ({len(rr)})</summary>{ul(rr)}</details>'
        wy = [(e, *why[e]) for e in names if e in why]
        if len(wy) >= 2:  # the core routines; a lone leg raise on Push / Shoulders needs no fold
            extra += ('<details class="rr"><summary>Why these exercises</summary><ul>'
                      + "".join(f"<li><b>{escape(e)}</b>: {escape(a)}. <i>For:</i> {escape(g)}.</li>" for e, a, g in wy) + "</ul></details>")
        hook = plugin_routine(r["key"])  # a plugin may rewrite the rows, add HTML under them and cards after the routine
        h = hook({**r, "hidden": i > 0}, common) if hook else {}
        plugin_result("strength.html", {"data": h.get("data"), "script": h.get("script")})
        cards.append(routine_html(r["name"], r["when"], h.get("ex", r["ex"]), r["intro"], h.get("after", r["after"]), extra, key=r["key"], hidden=i > 0))
        cards.append(h.get("cards", ""))
    on = ' class="on"'
    pick = "".join(f'<button data-r="{r["key"]}"{on if i == 0 else ""}>{escape(r["short"])}</button>' for i, r in enumerate(items))
    hist = table(["Set on", "Plan and what changed"], [[f'<span style="white-space:nowrap">{date.fromisoformat(v["date"]).strftime("%-d %b %Y")}</span>',
                 f'<b>{escape(v["summary"])}</b><ul style="margin:4px 0 0">' + "".join(f"<li>{x}</li>" for x in v["changes"]) + "</ul>"] for v in STRENGTH_PLANS[::-1]])
    return f"""<p class="sub">Priorities, in order: {prio}.</p>
<span id="legs"></span><div class="toggle wrap rpick" role="tablist" aria-label="Routine">{pick}</div>
{"".join(cards)}
<p class="small">Leg sessions: when to do them, the phases and heavy vs light weeks are on <a href="plan.html#legs">Plan → How it works → the leg programme</a>.</p>
<details class="full"><summary>The week and the rules</summary><div class="grid two">
{box("tip", "The week", ul(p["week"]))}
{box("note", "Rules", ul(p["rules"]))}
</div></details>
<div class="card" id="plan-history"><h3>Plan history</h3>
<p class="small">Newest first: what each version changed. Every version is kept in full in <code>data/strength_plans.json</code>.</p>
{details(f"All {len(STRENGTH_PLANS)} versions", hist)}</div>"""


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
        return page("strength.html", "Strength", "Hevy strength sessions.", "<h1>Strength</h1><p>No Hevy data yet.</p>", {}, "", UPDATED)
    end = date.fromisoformat(UPDATED)
    first = date.fromisoformat(STRENGTH[0]["date"])
    mon = lambda d: d - timedelta(days=d.weekday())

    # ── consistency: sessions per week by focus
    wk = defaultdict(lambda: defaultdict(int))
    for x in STRENGTH:
        wk[mon(date.fromisoformat(x["date"]))][x["focus"]] += 1
    weeks, m = [], mon(first)
    while m <= end:
        weeks.append(m)
        m += timedelta(days=7)
    cats = [{"key": w.isoformat(), "label": (w + timedelta(days=6)).strftime("%b %y") if any((w + timedelta(days=i)).day == 1 and (w + timedelta(days=i)).month in (1, 4, 7, 10) for i in range(7)) else "",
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
    bal_panes = [(v, lab, f'<div class="grid two"><div>{muscle_bars(bal[v])}<p class="small">Working sets a week by Hevy\'s primary muscle; colour = legs / push / pull / core. '
                          f'{bal[v]["total"]:.0f} sets and {bal[v]["sessions"]:.1f} sessions a week.</p></div><div>{bal_tables[v]}</div></div>') for v, lab, _ in wins]

    # leg patterns per month
    months, mm = [], date(first.year, first.month, 1)
    while mm <= end:
        months.append(mm)
        mm = date(mm.year + (mm.month == 12), mm.month % 12 + 1, 1)
    lp = defaultdict(lambda: defaultdict(int))
    for x in STRENGTH:
        for e in x["exercises"]:
            lp[x["date"][:7]][e["pattern"]] += len(e["sets"])
    mcats = [{"key": m_.isoformat(), "label": m_.strftime("%b %y") if m_.month in (1, 4, 7, 10) else "", "title": m_.strftime("%B %Y")} for m_ in months]
    pseries = [{"name": lab, "color": col, "values": [lp[m_.strftime("%Y-%m")].get(k, 0) for m_ in months]} for k, lab, col in LEG_PATTERNS]

    # ── main lifts: best e1RM per session
    hist = defaultdict(list)
    for x in STRENGTH:
        for e in x["exercises"]:
            bw = BW_LIFTS.search(e["name"]) and e["type"] in ("reps_only", "bodyweight_weighted")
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
    # one entry per movement (equipment variants together: you moved from dumbbells to barbells in Mar 2026), grouped like the plan's days;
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
                          "sub": f'{when_txt(x["date"])} · {x["minutes"]}\' in Hevy', "label": "load",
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

    # ── team sports (config.json → sports.load with play_hr), one match at a time: HR with the minutes played shaded
    def rec(a):  # seconds the watch was recording (the 10 s HR trace has None in pauses)
        return sum(10 for h in a["hr10"] if h)
    team_data, team_html = {}, ""
    for sp, t in TEAM.items():
        matches = [a for a in OTHER if a["sport"] == sp and a.get("hr10")][::-1]
        if not matches or not t["play_hr"]:  # no on-court threshold: nothing to shade
            continue
        foot = []
        for a in matches:
            def state(tt, a=a):
                return "on court" if any(p0 <= tt < p1 for p0, p1 in a["play"]) else "bench"
            foot.append({"label": date.fromisoformat(a["start_local"][:10]).strftime("%a %-d %b"),
                         "bands": [{"x0": p0 / 60, "x1": p1 / 60} for p0, p1 in a["play"]],
                         "points": [{"x": i / 6, "y": h, "title": f"{i // 6}:{i % 6}0 · {state(i * 10)}"} for i, h in enumerate(a["hr10"]) if h]})
        team_data[sp] = {"matches": foot, "playHr": t["play_hr"]}
        rows = [[date.fromisoformat(a["start_local"][:10]).strftime("%a %-d %b %Y"), f'{rec(a) / 60:.0f}\'' + (f' <span class="small">of {a["duration"] / 60:.0f}\'</span>' if a["duration"] - rec(a) > 120 else ""), f'{a["played"] / 60:.0f}\'',
                 f'{len(a["play"])}', f'{a["avg_hr"]:.0f}', str((a.get("coros") or {}).get("load") or "–")] for a in matches]
        team_html += (f'<h2>{escape(t["label"])}</h2>\n'
                      + card(f"c-team-{sp}", "Match by match", f"Heart rate from the watch; shaded = on court. A stretch counts as played when the 30-second median HR is {t['play_hr']}+ bpm "
                             f"(on court HR stays high, on the bench it falls within a couple of minutes); bench breaks under {t['play_min_s']} s count as play and play bursts under {t['play_min_s']} s (warm-up) don't. "
                             "HR falls more slowly than it rises, so each shift reads about half a minute long. Gaps in the line = the recording was paused. Hover for the minute; pick a match above the chart.")
                      + f'''\n<div class="card"><h3>Every match</h3><p class="desc">Recorded = time the watch was recording (when it was paused, "of" gives start to end); shifts = stretches on court. COROS load is the watch's own figure.</p>
{table(["Date", "Recorded", "Played", "Shifts", "Avg HR", "COROS load"], rows, num_cols=range(1, 6))}</div>\n''')

    # ── other sports, per season or year (the header switch)
    def o_cell(xs):  # hours only when every session has a duration (days from a log don't)
        if not xs:
            return "–"
        return str(len(xs)) + (f' · {sum(a["minutes"] for a in xs) / 60:.0f} h' if all(a["minutes"] is not None for a in xs) else "")

    def o_table(mode):
        osp = defaultdict(lambda: defaultdict(list))
        for a in OTHER_SPORTS:
            osp[a["sport"]][period_of(date.fromisoformat(a["date"]), mode)].append(a)
        for x in STRENGTH:  # the gym too, for comparison (agreed 2026-11-17): Hevy minutes, watch HR when recorded
            osp["gym"][period_of(date.fromisoformat(x["date"]), mode)].append(
                {"minutes": x["minutes"], "avg_hr": (x.get("hr") or {}).get("avg")})
        keys = sorted({k for v in osp.values() for k in v})
        rows = [[sp.capitalize()] + [o_cell(osp[sp][k]) for k in keys]
                + [f'{st.median(a["avg_hr"] for a in sum(osp[sp].values(), []) if a["avg_hr"]):.0f}' if any(a["avg_hr"] for a in sum(osp[sp].values(), [])) else "–"]
                for sp in sorted(osp, key=lambda s: -sum(len(v) for v in osp[s].values()))]
        return table(["Sport"] + keys + ["Median avg HR"], rows, num_cols=range(1, len(keys) + 2))

    # ── climbing: logged days + watch recordings (one per day), per season or year and breaks
    climbs = sorted({date.fromisoformat(a["date"]) for a in OTHER_SPORTS if a["sport"] == "climbing"})
    # sports whose days come from an app log (config.json → sports.day_logs), each since its first day
    firsts = [(sp, min(a["date"] for a in OTHER_SPORTS if a["sport"] == sp)) for sp in DAY_LOG_SPORTS if any(a["sport"] == sp for a in OTHER_SPORTS)]
    logged = " and ".join(f'{sp.capitalize() if i == 0 else sp} (since {date.fromisoformat(d).strftime("%b %Y")})' for i, (sp, d) in enumerate(firsts))
    log_txt = (f'{logged} {"comes" if len(firsts) == 1 else "come"} from {DAY_LOG_SOURCE}, one log per session day, plus the watch, '
               "which recorded only some: no hours where a session has no recording. ") if firsts else ""
    c_hr = {date.fromisoformat(a["date"]) for a in OTHER_SPORTS if a["sport"] == "climbing" and a["avg_hr"]}

    def c_table(mode):
        by_c = defaultdict(list)
        for d in climbs:
            by_c[period_of(d, mode)].append(d)
        rows = []
        for k in sorted(by_c):
            dd, p0 = by_c[k], period_start(k, mode)
            s0 = max(p0, climbs[0])
            p_end = min(p0.replace(year=p0.year + 1) - timedelta(days=1), end)
            n_weeks = max((p_end - s0).days + 1, 7) / 7
            longest = max([(b - a).days for a, b in zip(dd, dd[1:])] + [(p_end - dd[-1]).days])
            rows.append([k + (" (from " + s0.strftime("%-d %b") + ")" if s0 > p0 else "") + (" so far" if p_end == end else ""),
                         str(len(dd)), f"{len(dd) / n_weeks:.1f}", f"{min(len({mon(d) for d in dd}) / n_weeks, 1) * 100:.0f}%",
                         str(sum(1 for d in dd if d in c_hr)), str(longest)])
        return table([mode.capitalize(), "Sessions", "Per week", "Weeks with a session", "With watch HR", "Longest gap (days)"], rows, num_cols=range(1, 6))
    c_gaps = merge_breaks(climbs, end, CLIMB_BREAK)
    c_watch = [a for a in OTHER_SPORTS if a["sport"] == "climbing" and a.get("attempts")]
    c_att_rows = [[date.fromisoformat(a["date"]).strftime("%a %-d %b %Y"), escape(re.sub(r"^[^\w(]+", "", a["name"] or "")) or "–", str(a["minutes"]),
                   str(a["avg_hr"] or "–"), str(a["attempts"]["attempts"]), f'{a["attempts"]["per_hour"]:.0f}', str(a["attempts"]["peak"]),
                   str(a["attempts"]["max"]), f'{a["attempts"]["rest"] // 60}:{a["attempts"]["rest"] % 60:02d}' if a["attempts"]["rest"] else "–"]
                  for a in reversed(c_watch)]
    climb = []  # one session at a time: HR with each attempt shaded (rise start → peak), like a team sport's match chart
    for a in reversed(c_watch):
        if not a["attempts"].get("hr10"):
            continue
        sp = a["attempts"]["spans"]

        def c_state(t, sp=sp):
            k = next((j for j, (r0, r1) in enumerate(sp) if r0 <= t <= r1 + 10), None)
            return "rest" if k is None else f"attempt {k + 1}"
        nm = re.sub(r"^[^\w(]+", "", a["name"] or "")
        nm = re.sub(r"^Bouldering at |^Bouldering$", "", nm)
        d_ = date.fromisoformat(a["date"])  # the picker spans seasons: the year when it isn't this one
        climb.append({"label": d_.strftime("%a %-d %b" + (" %Y" if d_.year != end.year else "")) + (" · " + nm if nm else ""),
                      "bands": [{"x0": r0 / 60, "x1": r1 / 60} for r0, r1 in sp],
                      "points": [{"x": i / 6, "y": h, "title": f"{i // 6}:{i % 6}0 · {c_state(i * 10)}"} for i, h in enumerate(a["attempts"]["hr10"]) if h]})
    c_gap_rows = break_rows(c_gaps, end, why=False)
    r_days = [day(r) for r in RUNS]
    strip = break_strip([("Running", "var(--s1)", merge_breaks(r_days, end, STRENGTH_BREAK), None),
                         ("Gym", "var(--s2)", gaps, first),
                         ("Climbing", "var(--s3)", c_gaps, climbs[0] if climbs else None)], end)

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
    data = {"weeks": {"cats": cats, "series": wseries}, "patterns": {"cats": mcats, "series": pseries},
            "lifts": [{"group": m["group"], "name": m["name"], "recent": m["recent"], "last": date.fromisoformat(m["last"]).strftime("%-d %b %Y"), "variants": [{"name": n, "points": hist[n]} for n in m["variants"]]} for m in lifts], "gload": gload, "sess": sess,
            "easyLoad": round(st.median(easy_loads)) if easy_loads else None, "team": team_data, "climb": climb}
    body = f"""
<h1>Strength</h1>
<div class="toggle tabs" role="tablist"><button data-tab="plan" class="on">Plan</button><button data-tab="progress">Progress</button><button data-tab="other-sports">Other sports</button></div>
<section data-tab="plan">
<h2 id="plan">Plan · since {date.fromisoformat(STRENGTH_PLANS[-1]["date"]).strftime("%-d %b %Y")}</h2>
{strength_plan_html(STRENGTH_PLANS[-1])}
</section>
<section data-tab="progress" hidden>
<p class="lede">Every Hevy workout since {first.strftime("%-d %b %Y")} ({len(STRENGTH)} sessions), with the watch's heart rate where a recording overlaps it
({len(with_hr)} sessions, from {hr0.strftime("%b %Y")}). Older sessions from the paper notebook (back to 2021) appear here as they're typed into Hevy.
The plan, legs included, is on the <a href="#plan">Plan</a> tab; the leg sessions' timing and phases are on <a href="plan.html#legs">Plan → How it works</a>.</p>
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
{card("c-lifts", "Estimated 1-rep max", f"Best set of each session, as {WEIGHT_U} × (1 + reps / 30) (<a href='#sources'>Epley formula</a>) from sets of {E1RM_MAX_REPS} reps or fewer; a session with only higher-rep sets (up to {E1RM_ROUGH_MAX}) is a hollow point, a rough estimate that the table leaves out. Dumbbell weights are the total of both, as Hevy logs them. Pull-ups count your body weight ({wt_txt(BODYWEIGHT_KG)}, COROS profile) plus any added kg, so bodyweight and weighted sets compare directly. A movement done with dumbbells and with a barbell shows both as separate lines: a barbell usually reads ~10–20% higher for the same strength (it is more stable), so a step where you switched is the equipment, not progress. Grouped like the plan’s days; in each group, movements done in the last {LIFT_RECENT_DAYS // 7} weeks come first (most sessions first), then older ones, dimmed. Movements done in {LIFT_MIN_SESSIONS}+ sessions; pick one above the chart.")}
<div class="card"><h3>Summary</h3>{details("Best, latest and 6 months ago per lift", table(["Lift", "Sessions", f"Best e1RM ({WEIGHT_U})", "Latest", "Latest vs best", "vs 6 months ago"], lift_rows, num_cols=(1, 2, 3, 4, 5)))}</div>
<h2>Consistency</h2>
{card("c-weeks", "Sessions per week", f"Coloured by the session's focus: the routine's name when it names one area (Chest Day = push, Back Day = pull, Leg Day, Shoulder Day, Abs = core); mixed when it names two (Chest+Legs, Push+Pull), unless one region has at least 80% of the sets. With no area in the name, from the sets: core when at least half are core; else, leaving core, cardio, handstand holds and rotator-cuff sets out, shoulders when at least half are shoulder exercises (press, raises, rear-delt flyes), else the region (legs, push, pull) with at least half (a tie is mixed), else mixed. In the session log, ⚠ marks a named day where under half the sets matched its name. All time: {focus_note}.")}
<div class="card"><h3>Per season</h3><p class="desc">Per week counts every week of the season up to today (or from the first Hevy session). Run {DIST_U}/week for context.</p>
{by_period(season_rows)}</div>
<div class="card"><h3>Breaks of {STRENGTH_BREAK}+ days</h3><p class="desc">Running, gym and climbing on one time axis since {BREAKS_FROM.strftime("%b %Y")}. A short return doesn't end a break:
two breaks count as one when the return between them lasted {BREAK_RETURN_DAYS} days or less, or {BREAK_RETURN_N} sessions or fewer, and a short return followed by {BREAK_TAIL}+ more days off stays in the break too.
Coloured = doing the sport, dashed = a break, ticks inside it = the short returns. Days = the whole span. Hover for details; running breaks with the {DIST_U} before and after are on <a href="history.html">History</a>.</p>
{strip}
<div style="margin-top:14px"><h4>Gym</h4><p class="desc">Between two Hevy sessions. The notebook backfill may fill some of the older ones.</p>
{table(["Last session", "Back on", "Days", "Why"], gap_rows, num_cols=(2,))}</div>
<div style="margin-top:14px"><h4>Climbing</h4><p class="desc">Between two climbing days ({DAY_LOG_SOURCE} or the watch).</p>
{table(["Last session", "Back on", "Days"], c_gap_rows, num_cols=(2,))}</div></div>
<h2>Balance</h2>
<p class="sub">Injury-proofing first: the ratios below are rules of thumb for a runner who lifts, not lab norms. Green = at or past the aim.</p>
<div class="card"><div id="w-bal"></div>{win_panes("bal", bal_panes)}</div>
{card("c-patterns", "Leg work by movement, per month", "Working sets. Hinge and single-leg work build the hamstrings, glutes and hip control that running needs; squats and leg presses mostly the quads.")}
<h2>Effort and heart rate</h2>
{card("c-sess", "One session, set by set", f"Heart rate from the watch; shaded = a set. Hover for the exercise. Watch sets are paired with Hevy's in order, or by reps and weight when the counts differ; "
      f"a set not pressed on the watch is placed at the heart-rate spike where it should be ({n_inferred} so far); {n_untimed} Hevy sets had no clear spike and stay untimed. Pick a session above the chart.")}
{f"""<div class="card"><h3>Probably missing in Hevy</h3><p class="desc">Sets the watch recorded that no Hevy set matches (by order, reps and weight). Watch weights and reps are as typed or counted on the watch, so treat these as hints.</p>
{table(["Date", "Session", "After", "Watch says", "Minute"], extra_rows, num_cols=(4,))}</div>""" if extra_rows else ""}
<div class="card"><h3>Rest and effort by movement</h3><p class="desc">Sets paired with Hevy since {w0.strftime("%b %Y")}. Rest = until the next set started (pauses over {REST_MAX // 60}' left out).
Peak HR = highest in the set and the {20} s after it; drop = how far HR fell in the first minute of rest. For strength, heavy compound sets want 2–3' of rest; under {SHORT_REST} s suits accessories.</p>
{table(["Movement", "Sets", "Set time", "Median rest", f"Rests < {SHORT_REST} s", "Peak HR", "HR drop 1'"], mv_rows, num_cols=(1, 2, 3, 4, 5, 6))}</div>
{card("c-gload", "Load per gym session", f"From heart rate, the same way as runs{' and ' + team_txt(sep=' and ') if TEAM else ''}, in COROS units. For scale, an easy run since {w0.strftime('%b %Y')}: {data['easyLoad'] or '–'}. Heart rate misses most of what lifting costs the muscles, so this is the floor of a session's cost, not the whole of it.")}
<div class="grid two">
<div class="card"><h3>By focus</h3>{table(["Focus", "Sessions", "Avg HR", "Max HR", "Load", "Median rest"], focus_rows, num_cols=(1, 2, 3, 4, 5))}</div>
{box("tip", "Log reps in reserve", f"<p>{n_rpe} of {n_sets} working sets have an RPE in Hevy. Log it on the <b>last set of each exercise</b>: RPE 10 = 0 reps left (failure), 9 = 1, 8 = 2, 7 = 3. "
     "A last set at RPE 10 is fine on chest and back; on the leg programme's main lifts it should read 8 (2 in reserve). Once logged, effort × minutes can go into the training load next to runs and football.</p>")}
</div>
<h2>Sessions</h2>
<div class="card"><h3>Latest 15</h3>{table(log_head, rows_all[:15], num_cols=(3, 4, 5))}
{details(f"All {len(rows_all)} sessions", table(log_head, rows_all[15:], num_cols=(3, 4, 5)))}</div>
{sources_html("strength.html")}
</section>
<section data-tab="other-sports" hidden>
<h2>Other sports</h2>
<div class="card"><h3>Gym, climbing, swimming, padel and more</h3><p class="desc">Sessions that aren't runs{' or ' + team_txt() if TEAM else ''}: count · hours per season or year, and median average HR.
The gym row is every Hevy session, hours from Hevy, HR only from the watch-recorded ones.{slot("strength.html", "other-sports-desc")}
{log_txt}Not in the training load yet.</p>
{by_period(o_table)}</div>
{team_html}
{"<h2>Climbing</h2>" if climbs or c_att_rows else ""}
{f'''<div class="card"><h3>Per {by_period(lambda m: m, "span")}</h3><p class="desc">Session days logged in {DAY_LOG_SOURCE} or recorded on the watch. Per week counts every week of the period up to today (from the first log, {climbs[0].strftime("%-d %b %Y") if climbs else ""}).</p>
{by_period(c_table)}</div>''' if climbs else ""}
{card("c-climb", "Session by session", f"Heart rate from the watch (running median over {2 * ATTEMPT_SMOOTH + 1} s); shaded = an attempt, from where HR leaves the low to its peak "
      f"(a rise of {ATTEMPT_RISE}+ bpm, see Attempts per session below). HR peaks just after you come off the wall, so each band ends a few seconds late; "
      "a short easy problem that barely moves HR isn't counted. Gaps in the line = the recording was paused. Hover for the minute; pick a session above the chart.") if climb else ""}
{f'''<div class="card"><h3>Attempts per session</h3><p class="desc">Sessions recorded on the watch, from the heart rate: each rise of {ATTEMPT_RISE}+ bpm from the last low is an attempt
(bouldering: 20–60 s on the wall, HR peaks just after). Avg HR is the whole session, rests included, and is what counts for load; the median peak is how hard the attempts were.
Between = median time from one attempt's peak to the next.</p>
{table(["Date", "Session", "Min", "Avg HR", "Attempts", "Per hour", "Median peak", "Max HR", "Between"], c_att_rows, num_cols=range(2, 9))}</div>''' if c_att_rows else ""}
</section>
"""
    script = win_toggle("bal", bal_panes) + r"""
// routine picker (Plan tab): one routine at a time, always opening on the first; #legs, #r-<key> or #<key> picks one
(function(){const bs=[...document.querySelectorAll('.rpick button')];if(!bs.length)return;
  const show=k=>{bs.forEach(b=>b.classList.toggle('on',b.dataset.r===k));document.querySelectorAll('.routine[data-r]').forEach(r=>r.hidden=r.dataset.r!==k)};
  bs.forEach(b=>b.onclick=()=>show(b.dataset.r));
  const go=()=>{const h=decodeURIComponent(location.hash.slice(1)),k=h==='legs'?'legs-a':h.replace(/^r-/,'');if(bs.some(b=>b.dataset.r===k))show(k)};
  document.addEventListener('click',e=>{const a=e.target.closest('a[data-r]');if(!a||!bs.some(b=>b.dataset.r===a.dataset.r))return;
    e.preventDefault();show(a.dataset.r);history.replaceState(null,'','#r-'+a.dataset.r);
    document.querySelector('.rpick').scrollIntoView({behavior:'smooth'})});
  addEventListener('hashchange',go);go()})();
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
// one match chart per team sport (DATA.team: {sport: {matches, playHr}}), each with its own match picker
for(const [sp,T] of Object.entries(DATA.team||{})){const box=$('#c-team-'+sp);if(!box||!T.matches.length)continue;
  const draw=i=>{const F=T.matches[i];fresh(box,h=>lineChart(h,{height:260,x:{type:'num',fmt:'int',title:'min'},y:{fmt:'bpm',title:'bpm'},
    bands:F.bands,hlines:[{y:T.playHr,text:'on court ≥ '+T.playHr}],series:[{name:'HR',color:'var(--s6)',points:F.points,width:1.5,gap:0.5}],legend:false,crosshair:true}))};
  toggle(box,T.matches.map((f,i)=>({label:f.label,value:i,on:i===0})),draw);box.previousElementSibling.classList.add('wrap');draw(0)}
const climbBox=$('#c-climb');const drawClimb=i=>{const C=DATA.climb[i];fresh(climbBox,h=>lineChart(h,{height:260,x:{type:'num',fmt:'int',title:'min'},y:{fmt:'bpm',title:'bpm'},
  bands:C.bands,series:[{name:'HR',color:'var(--s6)',points:C.points,width:1.5,gap:0.5}],legend:false,crosshair:true}))};
if(climbBox&&DATA.climb.length){toggle(climbBox,DATA.climb.map((c,i)=>({label:c.label,value:i,on:i===0})),drawClimb);climbBox.previousElementSibling.classList.add('wrap');drawClimb(0)}
if(DATA.gload.length)lineChart($('#c-gload'),{height:240,x:{type:'time'},y:{fmt:'int',title:'load',min:0},series:DATA.gload,
  hlines:DATA.easyLoad?[{y:DATA.easyLoad,text:'easy run '+DATA.easyLoad}]:[]});
"""
    # Sources go inside the Progress tab (sources=False: page() would append them after the tabs)
    return page("strength.html", "Strength", "Hevy strength sessions: the plan, consistency, muscle balance, main lifts and heart rate.", body, data, script, UPDATED,
                periods=True, sources=False)


# The two leg sessions, shown on plan.html (How it works, with phases and timing) and on strength.html (Plan tab, next to the
# upper-body and core routines, in the same exercise-row format): one source, so the two pages can't drift apart.
# Same shape as the routines in STRENGTH_PLANS (exercise as in Hevy, sets × reps, note) plus a short intro / closing line (HTML).


def routine_html(name, when, ex, intro="", after="", extra="", key=None, hidden=False):
    """One session as a card of exercise rows: name and sets × reps on one line, the note under it (side by side on wide cards).
    Used for every routine on strength.html and for legs A / B on plan.html. intro / after / extra are HTML; the rest is escaped, except a note given as {"html": …} (a link)."""
    rows = "".join(f'<li><span class="en">{escape(e)}</span><span class="sr">{escape(sr)}</span>'
                   + (f'<span class="nt">{n['html'] if isinstance(n, dict) else escape(n)}</span>' if n else "") + "</li>" for e, sr, n in ex)
    attrs = (f' id="r-{key}" data-r="{key}"' if key else "") + (" hidden" if hidden else "")
    return (f'<div class="card routine"{attrs}><h3>{escape(name)} <span class="small">· {escape(when)}</span></h3>'
            + (f'<p class="ri">{intro}</p>' if intro else "") + f'<ol class="ex">{rows}</ol>'
            + (f'<p class="ri">{after}</p>' if after else "") + extra + "</div>")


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
            + sec("Hevy routines", li(r.get("hevy")))
            + sec("What to watch", li(r.get("watch_next")))
            + sec("Last review's watch items", li([f'**{x["item"]}**: {x["outcome"]}' for x in fu])))


def strength_reviews_html():
    """Reviews on strength.html: the latest open, older ones folded; a note until the first one exists."""
    if not STRENGTH_REVIEWS:
        return ('<h2 id="reviews">Reviews</h2><div class="card"><p class="desc">No strength review yet. One runs at the end of each running block '
                '(next: end of the 10K block, 27 Dec 2026) or when asked, with <code>/sports-strength-review</code>.</p></div>')
    span = lambda r: f'{fdate(r["window"]["from"])} – {fdate(r["window"]["to"], True)}'
    latest, older = STRENGTH_REVIEWS[0], STRENGTH_REVIEWS[1:]
    return (f'<h2 id="reviews">Reviews</h2><div class="card" data-toc="Review {fdate(latest["date"])}"><h3>{fdate(latest["date"], True)} '
            f'<span class="small">{span(latest)}</span></h3>{strength_review_body(latest)}</div>'
            + "".join(f'<div class="card">{details(f"""{fdate(r["date"], True)} · {r["verdict"][:80]}""", strength_review_body(r))}</div>' for r in older))
