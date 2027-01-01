"""races.html: goal races and race plans, endurance curve, results, build-ups, trail; race rating."""

import gzip
import json
import math
import re
import statistics as st
from collections import defaultdict
from datetime import date, timedelta
from html import escape


from config import CACHE_DIR, EFF_U, FT_PER_M, GRADE_K, GRADE_U, IMPERIAL, KM_PER_UNIT, REF_HR, VAM_U
from .no_runs import no_runs_box
from .common import section, RECENT, CLIMB_GRADE, CLIMB_SEG, DAYS, DIST_U, D_KM, ELEV_U, HEALTH, PACE_U, PERIODS, PLAN, RACES_DOC, RUNS, RUNS_DOC, TODAY, UPDATED, best_efforts, race_exponent, box, by_period, card, day, dist_txt, dur, elev_txt, km_in_window, ms, pace, page, parse_time, parts_txt, period_keys, period_of, race_distance, rich, run_link, score_cls, slot, table, tiles, when_txt


# ══ races.html ═══════════════════════════════════════════════════════════════

TRAIL_CLIMB_M = 100   # effort-km: 1 km per this many metres of climbing (a personal factor couldn't be fitted yet: README)
TRAIL_REF_HR = 170    # effort-km/h is shifted to this HR along the HR/speed slope (races sit at 165-175)
HILL_M_PER_KM, HILL_MIN_KM = 25, 3   # hilly training runs in the trail table: at least this steep and this long
TRAIL_MIN_HILLS = 3                  # no trail race yet: the trail section shows from this many hilly runs
CLIMB_RULE = f"1 mi per {TRAIL_CLIMB_M * 5.28:.0f} ft" if IMPERIAL else f"1 km per {TRAIL_CLIMB_M} m"  # the effort-distance rule, as shown
SLOPE = RUNS_DOC.get("hr_speed_slope") or 29.3  # bpm per m/s, between-run (metrics.py → pooled_slope)


def climb_trend(by_year):
    """Least-squares line of climb VAM on m/km over all points, as two points for the chart (or None with < 4 points)."""
    pts = [(p["x"], p["y"]) for ps in by_year.values() for p in ps]
    if len(pts) < 4:
        return None
    mx, my = st.mean(x for x, _ in pts), st.mean(y for _, y in pts)
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    if not sxx:
        return None
    b = sum((x - mx) * (y - my) for x, y in pts) / sxx
    lo, hi = min(x for x, _ in pts), max(x for x, _ in pts)
    return [{"x": lo, "y": round(my + b * (lo - mx))}, {"x": hi, "y": round(my + b * (hi - mx))}]


def trail_efforts():
    """Trail races (races.json kind trail) and hilly training runs since recent_from, oldest first: {date, name, run, race, effort, km, gain,
    mt, hr, eff (effort-km/h), eff_ref (at TRAIL_REF_HR)}. Effort-km = km + gain / TRAIL_CLIMB_M."""
    races = {x["id"]: x for x in RACES_DOC["races"]}
    out = []
    for r in RUNS:
        km, mt, hr = (r.get("distance") or 0) / 1000, r.get("moving_time") or 0, r.get("avg_hr")
        if r["start_local"] < RECENT or not km or not mt or not hr:
            continue
        gain = r.get("elevation_gain") or 0
        rc = races.get(r["id"])
        race = bool(rc and rc["kind"] == "trail")
        if not race and not (r["type"] in ("easy", "steady", "long") and km >= HILL_MIN_KM and gain / km >= HILL_M_PER_KM):
            continue
        v = (km * 1000 + gain * 1000 / TRAIL_CLIMB_M) / mt  # effort metres per second
        out.append({"date": r["start_local"][:10], "name": rc["name"] if rc else r["name"], "run": r, "race": race,
                    "effort": (rc.get("effort") or "race") if rc else "training", "km": km, "gain": gain, "mt": mt, "hr": hr,
                    "eff": v * 3.6, "eff_ref": (v + (TRAIL_REF_HR - hr) / SLOPE) * 3.6})
    return sorted(out, key=lambda e: e["date"])


def event_name(x):
    """A race's event, from `event` (races.json) or its name without distance, year, time, brackets and emoji."""
    n = x.get("event") or x.get("name") or x.get("race") or ""
    n = re.sub(r"^\s*\d+(?:[.,]\d+)?K\s+", "", n)
    n = re.sub(r"\([^)]*\)|\d+:\d\d(:\d\d)?|\b(19|20)\d\d\b", " ", n)
    return re.sub(r"[^\w'’.\-]+", " ", n).strip(" -.'’")


def event_key(x):
    return re.sub(r"[^\w]+", " ", event_name(x).lower()).strip()


def same_event(a, b):
    a, b = event_key(a), event_key(b)
    return bool(a and b) and (a == b or (min(len(a.split()), len(b.split())) >= 2 and (a.startswith(b + " ") or b.startswith(a + " "))))


DISTANCES = (5, 10, 21, 42)  # the All races filters' own buttons; the rest go under "Other"
REPEATED, REPEATED_MAX = 2, 10  # a race run this many times gets a button; at most so many


def race_filters(races):
    """All races' filters, as in Main lifts: a row by distance and kind, and one with the races run more than once, most repeated
    first. (html, each race's row attributes). One choice at a time; a choice that would leave every race in isn't offered."""
    keys, events = [], []
    for x in races:
        d = next((str(d) for d in DISTANCES if x.get("label_km") and int(x["label_km"]) == d and x["label_km"] - d < 0.2), "other")
        keys.append(["d" + d] + (["trail"] if x["kind"] == "trail" else []))
        e = next((e for e in events if same_event(x, e[0])), None)
        if e:
            e.append(x)
        else:
            events.append([x])
    top = sorted((e for e in events if len(e) >= REPEATED), key=lambda e: -len(e))[:REPEATED_MAX]  # newest first within the same count
    for n, e in enumerate(top):
        for x in e:
            keys[races.index(x)].append(f"e{n}")
    count = lambda k: sum(k in q for q in keys)
    button = lambda k, name: f'<button type="button" data-rf="{k}" aria-pressed="false">{escape(name)} <small>{count(k)}</small></button>'
    kinds = [button(k, n) for k, n in [*((f"d{d}", f"{d}K") for d in DISTANCES), ("dother", "Other"), ("trail", "Trail")] if 0 < count(k) < len(races)]
    names = [button(f"e{n}", event_name(e[0])) for n, e in enumerate(top) if len(e) < len(races)]
    row = lambda label, b: f'<div class="toggle wrap"><span class="lg">{label}</span>{"".join(b)}</div>'
    every = f'<button type="button" data-rf="" class="on" aria-pressed="true">All <small>{len(races)}</small></button>'
    html = (row("Type", [every, *kinds]) + (row("Race", names) if names else "")) if kinds or names else ""
    return f'<div class="liftpick" id="race-filter">{html}</div>' if html else "", [f'data-rf="{" ".join(q)}"' for q in keys]


def races_page():
    end = date.fromisoformat(UPDATED)
    fit = HEALTH["fitness"] or {}
    by_id = {r["id"]: r for r in RUNS}

    # endurance: race pace by distance vs Riegel and the personal fit
    race_pts = []
    for rc in RACES_DOC["races"]:
        if not (rc["use_in_model"] and rc["label_km"]):
            continue
        run = by_id.get(rc["id"], {})
        t = parse_time(rc["official_time"]) or run.get("moving_time")
        if rc["official_time"] and rc["label_km"] >= 21 and len(rc["official_time"].split(":")) == 2:
            t = run.get("moving_time")  # "1:40" style names are h:mm; trust the recording instead
        dist = race_distance(rc["label_km"])
        if t:
            race_pts.append({"x": dist, "y": t / dist, "title": rc["name"], "sub": f"{when_txt(rc['date'])} · {dur(t)}", "label": "race pace"})
    best = best_efforts()
    t10 = best["10k"][0] if "10k" in best else None  # no run of 10 km yet: no curves, only the races
    exp_hm, exp_m = race_exponent("hm", best), race_exponent("m", best)
    xs = [math.log(D_KM[k]) for k in best]
    ys = [math.log(best[k][0]) for k in best]
    mx, my = (st.mean(xs), st.mean(ys)) if xs else (0, 0)
    exp_fit = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / sum((a - mx) ** 2 for a in xs) if len(xs) >= 2 else 1.06
    grid_d = [5, 6, 7, 8, 10, 12, 15, 18, 21.0975, 25, 30, 35, 42.195]
    riegel = [{"x": d, "y": t10 * (d / 10) ** 1.06 / d} for d in grid_d] if t10 else []
    mine = [{"x": d, "y": t10 * (d / 10) ** exp_fit / d} for d in grid_d] if t10 else []
    coros = [{"x": d, "y": parse_time(fit[k]) / d, "label": "COROS prediction",
              "extra": [{"value": fit[k], "label": "predicted finish"}]}
             for d, k in ((5, "pred_5k"), (10, "pred_10k"), (21.0975, "pred_hm"), (42.195, "pred_m")) if fit.get(k)]
    pr_pts = [{"x": D_KM[k], "y": best[k][0] / D_KM[k], "label": f"PR {dur(best[k][0])}", "title": best[k][1]["name"],
               "sub": when_txt(best[k][1]["start_local"])} for k in best]

    hm_pace = best["hm"][0] / D_KM["hm"] if "hm" in best else None

    # build-ups before half/full marathons
    build_rows = []
    for rc in RACES_DOC["races"]:
        if not (rc["use_in_model"] and rc["label_km"] and rc["label_km"] >= 21):
            continue
        rd = date.fromisoformat(rc["date"])
        sel, km12 = km_in_window(rd, 12)
        _, km4 = km_in_window(rd - timedelta(weeks=2), 4)
        longest = max(((r.get("distance") or 0) / 1000 for r in sel), default=0)
        n15 = sum(1 for r in sel if (r.get("distance") or 0) >= 15000)
        run = by_id.get(rc["id"], {})
        t = run.get("moving_time")
        dist = race_distance(rc["label_km"])
        build_rows.append([rc["date"], run_link(rc["id"], rc["name"]), dist_txt(km12 / 12, ".0f", False), dist_txt(km4 / 4, ".0f", False), dist_txt(longest, ".1f", False), str(n15),
                           dur(parse_time(rc["official_time"]) if rc["official_time"] and len(rc["official_time"].split(":")) == 3 else t),
                           pace(t / dist if t else None)])
    build_rows.reverse()

    # race list + progression
    race_rows, prog = [], {10: [], 21: []}
    for rc in reversed(RACES_DOC["races"]):
        run = by_id.get(rc["id"], {})
        t = run.get("moving_time")
        if rc["official_time"]:
            pt = parse_time(rc["official_time"])
            if rc["label_km"] and rc["label_km"] >= 21 and len(rc["official_time"].split(":")) == 2:
                pt = None
            t = pt or t
        dist = race_distance(rc["label_km"]) if rc["label_km"] else (run.get("distance") or 0) / 1000
        if run.get("distance") and abs(run["distance"] / 1000 - dist) / dist > 0.08:  # partial / mislabelled: trust the recording
            dist = run["distance"] / 1000
        # a trail tag on every trail race; the note (why it's out of the endurance model) as a pill for the other excluded races
        flag = (' <span class="pill tag-trail">trail</span>' if rc["kind"] == "trail" else "") + \
               (f' <span class="pill">{escape(rc["note"])}</span>' if not rc["use_in_model"] and rc["kind"] != "trail" and rc["note"] else "")
        rt = race_rating(rc)
        race_rows.append([rc["date"], run_link(rc["id"], rc["name"]) + flag, rating_badge(rt), dur(t), pace(t / dist if t and dist else None),
                          f"{run.get('avg_hr'):.0f}" if run.get("avg_hr") else "–", elev_txt(run.get('elevation_gain') or 0, ".0f", False)])
        if rc["use_in_model"] and rc["label_km"] in (10, 21) and t:
            prog[int(rc["label_km"])].append({"x": ms(rc["date"]), "y": t, "title": rc["name"], "label": "finish",
                                              "sub": f"{when_txt(rc['date'])} · {pace(t / dist)}{PACE_U}"})
    race_filter, row_keys = race_filters(RACES_DOC["races"][::-1])

    def pr_line(pts):
        out, best_ = [], None
        for p in sorted(pts, key=lambda p: p["x"]):
            best_ = p["y"] if best_ is None else min(best_, p["y"])
            out.append({"x": p["x"], "y": best_})
        return out

    # best efforts per season / year
    pkeys = {mode: period_keys(mode, date(1900, 1, 1)) for mode, _ in PERIODS}
    by_key = {mode: defaultdict(list) for mode, _ in PERIODS}
    for r in RUNS:
        for mode, _ in PERIODS:
            by_key[mode][period_of(day(r), mode)].append(r)
    be_rows = {}
    for mode, _ in PERIODS:
        be_rows[mode] = []
        for key in reversed(pkeys[mode]):
            row = [key]
            for k in ("1k", "5k", "10k", "hm"):
                vals = [r["best"][k] for r in by_key[mode][key] if r.get("best", {}).get(k)]
                row.append(dur(min(vals)) if vals else "–")
            be_rows[mode].append(row)

    # trail: races + hilly training runs, effort-km/h raw and at a fixed HR (trail_efforts)
    trail_rows, trail_pts, hill_pts, climb_pts = [], [], [], {}
    for e in reversed(trail_efforts()):
        r, km, gain, mt = e["run"], e["km"], e["gain"], e["mt"]
        gap = 1000 / r["gap_speed"] if r.get("gap_speed") else None
        cv = r.get("climb_vam")  # metres per hour on the climbing stretches only (metrics.py → climb_vam)
        tag = (f' <span class="pill tag-trail">{escape(e["effort"])}</span>' if e["race"] else ' <span class="pill">training</span>')
        trail_rows.append([e["date"], run_link(e["run"]["id"], e["name"]) + tag, dist_txt(km, ".1f", False), elev_txt(gain, ".0f", False), f"{gain / km * GRADE_K:.0f}", dur(mt), pace(gap),
                           f'<span title="{elev_txt(r["climb_m"])} gained in {r["climb_s"] / 60:.0f} min of climbing">{round(cv * FT_PER_M)}</span>' if cv else "–",
                           f"{e['eff'] / KM_PER_UNIT:.1f}", f"{e['hr']:.0f}", f"<b>{e['eff_ref'] / KM_PER_UNIT:.1f}</b>"])
        pt = {"x": ms(e["date"]), "y": round(e["eff_ref"] / KM_PER_UNIT, 2), "title": e["name"], "label": f"{EFF_U}/h at HR {TRAIL_REF_HR}",
              "sub": f"{when_txt(e['date'])} · {dist_txt(km, ".1f")} · +{elev_txt(gain, ".0f")} · {dur(mt)}",
              "extra": [{"value": f"{e['eff'] / KM_PER_UNIT:.1f}", "label": f"{EFF_U}/h as run"}, {"value": f"{e['hr']:.0f}", "label": "avg HR"}]
                       + ([{"value": e["effort"], "label": "effort"}] if e["race"] else [])}
        (trail_pts if e["race"] else hill_pts).append(pt)
        if r.get("climb_vam"):  # climbing speed against steepness, one series per year
            climb_pts.setdefault((e["date"][:4], e["race"]), []).append(
                {"x": round(gain / km * GRADE_K), "y": round(r["climb_vam"] * FT_PER_M), "title": e["name"], "label": f"climb VAM ({VAM_U})",
                 "sub": f"{when_txt(e['date'])} · {dist_txt(km, ".1f")} · +{elev_txt(gain, ".0f")}", "extra": [{"value": f"{gain / km * GRADE_K:.0f}", "label": GRADE_U},
                 {"value": e["effort"], "label": "kind"}, {"value": f"{e['hr']:.0f}", "label": "avg HR"}]})

    # Next races: one row of short cards (link down to the plan), then each race's full plan at full width
    nxt = [g for g in RACES_DOC["goals"] if date.fromisoformat(g["date"]) >= TODAY]
    cards = "".join(
        f'<a class="tile" href="run.html#race-{g["date"]}"><div class="label">{date.fromisoformat(g["date"]).strftime("%a %-d %b %Y")}'
        f' · {(date.fromisoformat(g["date"]) - TODAY).days} days</div><div class="value sm">{escape(g["race"])}</div>'
        f'<div class="foot"><b>{escape(g.get("target", "–"))}</b>{(" · " + escape(g["summary"])) if g.get("summary") else ""}'
        f'</div></a>' for g in nxt)
    next_plans = f'<div class="grid racecards">{cards}</div>' + "".join(race_plan_box(g) for g in nxt if g.get("plan"))
    upcoming = "".join(f'<a class="goal" href="run.html#race-{g["date"]}"><b>{escape(g["race"])}</b> · {escape(g["date"])} · {(date.fromisoformat(g["date"]) - TODAY).days} days · target {escape(g.get("target", "–"))}</a>'
                       for g in RACES_DOC["goals"] if date.fromisoformat(g["date"]) >= TODAY)
    if not RUNS and not RACES_DOC["races"]:  # nothing run yet: the goal races, and the box for the rest
        return page("races.html", "Races", "Goal races and race plans, how pace holds up with distance, every result and PR, and build-ups before long races.",
                    '<h1>Races</h1><p class="lede">What\'s next, and once you run: how your pace holds up with distance, every result and PR.</p>'
                    + (f'<h2 id="next">Next races</h2>{next_plans}' if nxt else "") + no_runs_box(), {}, "", UPDATED, sources=False)
    data = {"endurance": {"races": race_pts, "riegel": riegel, "mine": mine, "coros": coros, "prs": pr_pts},
            "p10": prog[10], "p10pr": pr_line(prog[10]), "p21": prog[21], "p21pr": pr_line(prog[21]), "trail": trail_pts, "hills": hill_pts,
            "climb": [{"year": y, "race": race, "points": p} for (y, race), p in sorted(climb_pts.items())], "climbTrend": climb_trend(climb_pts)}
    trail = trail_efforts()
    trail_ready = any(e["race"] for e in trail) or len(trail) >= TRAIL_MIN_HILLS
    end_dists = {round(p["x"], 1) for p in race_pts + pr_pts if p["x"] >= 4.5}
    steep = max((e for e in trail if e["race"]), key=lambda e: e["gain"] / e["km"], default=None)
    steepest = f' (the steepest race: {escape(steep["name"])}, {steep["gain"] / steep["km"] * GRADE_K:.0f} {GRADE_U})' if steep else ""
    p_cards = (section("races.html", card("c-p10", "10K times", "Dots are races; the line is your best time to date. Lower is faster."), prog[10], "10K times", "with your first 10K race")
               + section("races.html", card("c-p21", "Half-marathon times", "Dots are races; the line is your best time to date."), prog[21], "Half-marathon times", "with your first half-marathon race"))
    endurance_txt = ((f'If race times followed the usual endurance curve (<a href="#sources">Riegel</a>, exponent 1.06), your 10K best of {dur(t10)} would predict\n'
                      f"{dur(t10 * (D_KM['hm'] / 10) ** 1.06)} for the half and {dur(t10 * (D_KM['m'] / 10) ** 1.06)} for the marathon.")
                     + ("\nYour actual bests imply an exponent of " + " and ".join(f"<b>{e:.2f}</b> up to the {n}" for e, n in ((exp_hm, "half"), (exp_m, "marathon")) if e) + "."
                        if exp_hm or exp_m else "")
                     if t10 else "No run of 10 km or longer yet: the endurance curve starts with the first one.")
    body = f"""
<h1>Races</h1>
<p class="lede">What's next and how you race: the goal races and how to run them, how your pace holds up with distance, every result and PR, and the build-up behind each long race.
Week-by-week training is on <a href="plan.html">Plan</a>.</p>
<div class="goals">{upcoming}</div>
{tiles([
    *[(label, dur(best[k][0]), best[k][1]['start_local'][:10], f"run.html#{best[k][1]['id']}") if k in best else (label, "–", "not run yet")
      for k, label in (("10k", "10K best"), ("hm", "Half best"), ("m", "Marathon"))],
    *([("COROS predicts", f"{fit.get('pred_10k', '–')} · {fit.get('pred_hm', '–')}", "10K · half")] if fit else []),
    ("Races", str(len(RACES_DOC['races'])), f"{sum(1 for r in RACES_DOC['races'] if r['kind'] == 'trail')} trail"),
])}

<h2>Next races</h2>
{next_plans}
{slot("races.html", "next-races")}

<h2>Endurance: how pace holds up with distance</h2>
<p class="sub">{endurance_txt}</p>
{section("races.html", card("c-endurance", "Race pace by distance", "Faster is up. Blue dots are road races, orange dots your personal bests" + (", green dots COROS's current predictions" if fit else "") + "; lines are what each model predicts from your 10K best."),
         len(end_dists) >= 2, "Race pace by distance",  # no 10K yet: the text above says when it starts
         f"with best efforts or races at two distances of {dist_txt(5, 'g')} or more" if t10 else None, tag=None if t10 else "endurance")}
{slot("races.html", "endurance")}

<h2>Results</h2>
{f'<div class="grid two">{p_cards}</div>' if prog[10] and prog[21] else p_cards}
{section("races.html", f"""<div class="card" id="all-races"><h3>All races</h3><p class="desc">Detected from the "&lt;dist&gt;K &lt;name&gt; &lt;time&gt;" naming convention. <span class="pill tag-trail">trail</span> marks trail races (left out of the endurance analysis, like the races with a grey pill, which says why). Click a rating for its summary, or a race for its page.</p>
{race_filter}
{table(["Date", "Race", "Rating", "Time", "Pace", "Avg HR", f"Gain ({ELEV_U})"], race_rows, num_cols=(2, 3, 4, 5, 6), attrs=row_keys)}
<p class="small">{escape(RATING_LEGEND)} Only races with a goal and a plan (since the 2026/27 plan) are rated.</p></div>""", race_rows, "All races",
          'with your first race: name the run like "10K Valencia 44:30" (distance, name, time)', tag="races")}
<div class="card"><h3>Best efforts by season or year</h3><p class="desc">Fastest segment of each distance inside any run (not only races).</p>
{by_period(lambda m: table([m.capitalize(), "1 km", "5 km", "10 km", "Half"], be_rows[m], num_cols=(1, 2, 3, 4)))}</div>

{section("races.html", f"""<h2>Build-ups before long races</h2>
<div class="card"><h3>Half and full marathons</h3><p class="desc">Volume in the 12 weeks before each race, and the 4 weeks before the taper (weeks −6 to −2).</p>
{table(["Date", "Race", f"{DIST_U}/wk 12 wk", f"{DIST_U}/wk peak 4", f"Longest ({DIST_U})", "Runs ≥ 15 km", "Time", "Pace"], build_rows, num_cols=(2, 3, 4, 5, 6, 7))}</div>
{slot("races.html", "build-ups")}""", build_rows, "Build-ups before long races", "after your first half or full marathon", tag="build-ups")}

{section("races.html", f"""<h2>Trail races</h2>
<p class="sub">Trail times can't be compared directly: courses differ in climbing and terrain. "{EFF_U.capitalize()} per hour" (distance + {CLIMB_RULE} of climbing)
makes them roughly comparable, and <b>at HR {TRAIL_REF_HR}</b> it also takes out how hard each one was run: the same shift along your HR/speed slope
({SLOPE:.0f} bpm per m/s) that pace at {REF_HR} bpm uses. That last column is the one to follow for progress. Hilly training runs (≥ {HILL_M_PER_KM * GRADE_K:.0f} {GRADE_U}, {dist_txt(HILL_MIN_KM, "g")} or more, no interval sessions) add points between races;
they are shorter and further from {TRAIL_REF_HR} bpm, so they read higher and noisier. <b>Climb VAM</b> is {"feet" if IMPERIAL else "metres"} gained per hour on the climbs only ({elev_txt(CLIMB_SEG, ".0f")} stretches rising ≥ {CLIMB_GRADE:.0%}, hover for the {"feet" if IMPERIAL else "metres"} and minutes): how fast you go up, apart from the flats and descents.
It also rises with steepness (on steep ground you gain more height per minute even walking), so read it next to {GRADE_U}. Strava's grade-adjusted pace (GAP) is shown where Strava's export has it.</p>
<div class="card" id="trail-charts"><h3>Trail progress</h3>
<div class="toggle" role="tablist" aria-label="Trail chart"><button data-pane="effort" class="on">{EFF_U.capitalize()}/h at HR {TRAIL_REF_HR}</button><button data-pane="climb">Climbing vs steepness</button></div>
<div data-pane-body="effort"><p class="desc">Am I fitter on hills? Higher is fitter. Green: trail races; grey: hilly training runs. Hover for the effort as run and the average HR.</p><div class="chart" id="c-trail"></div></div>
<div data-pane-body="climb" hidden><p class="desc">Do I climb well for the gradient? Climb VAM (up) against the course's {GRADE_U} (across), coloured by year, filled dots = races, hollow = training runs; the dashed line is the trend over all points. Above it = climbed faster than the gradient alone explains. Not HR-adjusted, so a race sits higher than an easy run.</p><div class="chart" id="c-climb"></div></div>
</div>
<div class="card">{table(["Date", "Race or run", DIST_U, f"Gain ({ELEV_U})", GRADE_U, "Time", "GAP", f"Climb VAM ({VAM_U})", f"{EFF_U.capitalize()}/h", "Avg HR", f"@ HR {TRAIL_REF_HR}"], trail_rows, num_cols=tuple(range(2, 11)))}
<p class="small">Pills: how a race was run (race / controlled / easy, races.json → <code>effort</code>), or <i>training</i>. Steep courses read slow on the {CLIMB_RULE} rule{steepest}; a personal climb factor needs more hilly runs with altitude first (docs/metrics.md → Races and trail).</p></div>
{slot("races.html", "trail")}""", trail_ready, "Trail races",
          f"with your first trail race, or {TRAIL_MIN_HILLS} hilly runs ({HILL_M_PER_KM * GRADE_K:.0f} {GRADE_U} or steeper, {dist_txt(HILL_MIN_KM, 'g')} or more)", tag="trail")}
"""
    script = r"""
const E=DATA.endurance;
lineChart($('#c-endurance'),{height:300,x:{type:'log',fmt:'dist',ticks:[5,10,15,21.0975,30,42.195],min:4.5,max:44},y:{fmt:'pace',invert:true,title:'min/km'},
  series:[{name:'Riegel 1.06 from 10K PR',color:'var(--ink-3)',points:E.riegel,width:1.5,noTip:true},
          {name:'Your fitted curve',color:'var(--s2)',points:E.mine,noTip:true},
          {name:'Road races',color:'var(--s1)',points:E.races,line:false,dots:true,r:4,dotOpacity:.75},
          {name:'Personal bests',color:'var(--s2)',points:E.prs,line:false,dots:true,r:5},
          {name:'COROS prediction',color:'var(--s3)',points:E.coros,line:false,dots:true,r:5}]});
lineChart($('#c-p10'),{height:240,x:{type:'time'},y:{fmt:'dur'},series:[{name:'Best to date',color:'var(--s2)',points:DATA.p10pr,noTip:true},
  {name:'10K race',color:'var(--s1)',points:DATA.p10,line:false,dots:true}],ml:50});
lineChart($('#c-p21'),{height:240,x:{type:'time'},y:{fmt:'dur'},series:[{name:'Best to date',color:'var(--s2)',points:DATA.p21pr,noTip:true},
  {name:'Half marathon',color:'var(--s1)',points:DATA.p21,line:false,dots:true}],ml:60});
// All races: one filter at a time, a second click on it shows them all again
{const bs=[...document.querySelectorAll('#race-filter button')],rows=document.querySelectorAll('#all-races tr[data-rf]');
bs.forEach(b=>b.addEventListener('click',()=>{const k=b.classList.contains('on')?'':b.dataset.rf;bs.forEach(x=>{const on=x.dataset.rf===k;x.classList.toggle('on',on);x.setAttribute('aria-pressed',on)});
  rows.forEach(r=>{r.hidden=!!k&&!r.dataset.rf.split(' ').includes(k)})}))}
const CY=['var(--s5)','var(--s1)','var(--s4)','var(--s3)','var(--s2)','var(--s6)'];
// trail charts: one card, a toggle between the two; the hidden one is drawn on first show (a hidden chart has no width)
const TC={drawn:{effort:true}};
document.querySelectorAll('#trail-charts .toggle button').forEach(b=>b.addEventListener('click',()=>{
  document.querySelectorAll('#trail-charts .toggle button').forEach(x=>x.classList.toggle('on',x===b));
  document.querySelectorAll('#trail-charts [data-pane-body]').forEach(x=>x.hidden=x.dataset.paneBody!==b.dataset.pane);
  if(!TC.drawn[b.dataset.pane]){TC.drawn[b.dataset.pane]=true;TC[b.dataset.pane]()}}));
TC.climb=()=>lineChart($('#c-climb'),{height:280,x:{type:'num',fmt:'num',title:'course $GRADE_U'},y:{fmt:'num',title:'$VAM_U on climbs'},
  series:[...(DATA.climbTrend?[{name:'Trend',color:'var(--ink-3)',points:DATA.climbTrend,width:1.5,dash:'5 4',noTip:true}]:[]),
    // colour = year, filled = race, hollow = training; the legend lists the years once, then the two dot styles
    ...(()=>{const ys=[...new Set(DATA.climb.map(c=>c.year))];const col=y=>CY[ys.indexOf(y)%CY.length];
      return [...ys.map(y=>({name:y,color:col(y),points:[],line:false,dots:true})),  // legend only: one filled dot per year
        ...DATA.climb.map(c=>({name:c.year,color:col(c.year),points:c.points,line:false,dots:true,r:c.race?5.5:4,hollow:!c.race,hideLegend:true}))]})(),
    {name:'race',color:'var(--ink-2)',points:[],line:false,dots:true},{name:'training',color:'var(--ink-2)',points:[],line:false,dots:true,hollow:true}]});
lineChart($('#c-trail'),{height:280,x:{type:'time'},y:{fmt:'num',title:'$EFF_U/h'},series:[{name:'Hilly training run',color:'var(--ink-3)',points:DATA.hills,line:false,dots:true,r:3.5},{name:'Trail race',color:'var(--s3)',points:DATA.trail,line:false,dots:true,r:5}]});
""".replace("$GRADE_U", GRADE_U).replace("$VAM_U", VAM_U).replace("$EFF_U", EFF_U)
    return page("races.html", "Races", "Goal races and race plans, how pace holds up with distance, every result and PR, and build-ups before long races.", body, data, script, UPDATED, periods=True)


def race_plan_box(g, own_page=False):
    """A goal race's race-day plan as a tip box with an anchor (races.html, overview); on the race's own page, without the anchor
    (it would scroll past the title) and the links that page already has."""
    d = date.fromisoformat(g["date"])
    title = f'{g["race"]} · {d.strftime("%a %-d %b")}' + (f', {g["start"]}' if g.get("start") else "")
    inner = f'<p>{rich(g["plan"])}</p>'
    rc = next((x for x in RACES_DOC["races"] if x["date"] == g["date"]), None)
    if rc and (rt := race_rating(rc)):  # once it's been run: the rating, its parts and what cost points
        inner = (f'<p><b>How it went</b>: rating {rating_badge(rt)} · {escape(parts_txt(rt))}'
                 + (f' · cost points: {escape("; ".join(rt["notes"]))}' if rt["notes"] else "")
                 + (f'<br><span class="small">Time estimate before the race: {dur(rt["estimate"][0])}–{dur(rt["estimate"][1])} '
                    f'({escape(rt["estimate"][2])}).</span>' if rt.get("estimate") else "")
                 + ' <a class="hint" href="races.html#all-races" title="how the race rating works">ⓘ</a></p>') + inner
    if not own_page:
        inner += f'<p class="small"><a href="run.html#race-{g["date"]}">Race page →</a></p>'
    if g.get("analysis") and not own_page:  # optional link to a one-off analysis page (archive/)
        inner += f'<p class="small"><a href="{escape(g["analysis"])}">Course and past-years analysis →</a></p>'
    if g.get("splits"):  # optional per-km plan {head, rows}: text and table side by side on wide screens
        sp = g["splits"]
        inner = (f'<div class="planwrap"><div>{inner}</div>'
                 + table(sp["head"], [[escape(c) for c in r] for r in sp["rows"]] + [splits_total(sp)], num_cols=tuple(range(1, len(sp["head"]) - 1)))
                 + "</div>")
    return box("tip", title, inner) if own_page else f'<div id="race-{g["date"]}">{box("tip", title, inner)}</div>'


def splits_total(sp):
    """Total row for a per-km plan table: each column of m:ss km times summed (the finish time of each goal); a column that only
    grows (cumulative times at the km signs) gives its last value; anything else (HR caps) stays empty."""
    sec = lambda c: int(c.split(":")[0]) * 60 + int(c.split(":")[1]) if re.fullmatch(r"\d{1,2}:\d\d", c) else None
    fmt = lambda t: f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"
    out = ["<b>Total</b>"]
    for j in range(1, len(sp["head"])):
        v = [sec(r[j]) for r in sp["rows"]]
        if None in v:
            out.append("")
        else:
            cum = all(b > a for a, b in zip(v, v[1:])) and v[-1] > 2 * v[0]
            out.append(f"<b>{fmt(v[-1] if cum else sum(v))}</b>")
    return out
QUAL_TOL = 5                                   # intensity: a single target pace ("4:35") means ± this many s/km
QUAL_FAST_ZERO, QUAL_SLOW_ZERO = 20, 30        # intensity: reps this many s/km faster / slower than the prescribed range score 0
QUAL_HR_ZERO = 0.5                             # intensity: share of a rep's time above the session's HR cap that scores 0


def _cap_share(tr, cap, climbs=False, km=None):
    """(share of time with HR above cap, seconds counted) over a rep_trace [s, m, HR, alt]; with climbs, only on CLIMB_SEG
    stretches rising ≥ CLIMB_GRADE; with km, only inside that kilometre (1-based)."""
    grade = {}
    if climbs:
        segs = defaultdict(list)
        for x in tr:
            if len(x) > 3 and x[3] is not None:
                segs[int(x[1] // CLIMB_SEG)].append(x)
        grade = {k: (v[-1][3] - v[0][3]) / (v[-1][1] - v[0][1]) for k, v in segs.items() if v[-1][1] > v[0][1]}
    over = tot = 0.0
    for a, b in zip(tr, tr[1:]):
        if b[2] is None or (km and int(b[1] // 1000) + 1 != km) or (climbs and grade.get(int(b[1] // CLIMB_SEG), 0) < CLIMB_GRADE):
            continue
        tot += b[0] - a[0]
        over += (b[0] - a[0]) if b[2] > cap else 0
    return (over / tot if tot else 0.0), tot


def race_execution(txt, run):
    """How a race kept its plan's HR cap ("HR ≤ 172", optionally "on climbs"): (0..1, note or None, share), or None when the text
    has no cap or the race has no rep_trace. Scored like a quality rep: 0 at QUAL_HR_ZERO of the time above the cap."""
    m = re.search(r"HR ≤ (\d+)( on climbs)?", txt or "")
    tr = run.get("rep_trace")
    if not m or not tr:
        return None
    cap, climbs = int(m.group(1)), bool(m.group(2))
    sh, secs = _cap_share(tr, cap, climbs)
    if not secs:
        return None
    note = None if not sh else (f'{re.sub(r"^[^\w(]+", "", run["name"])} ({day(run).strftime("%a %-d")}): HR over {cap} for {sh:.0%} '
                                f'of the {"climbing " if climbs else ""}time ({sh * secs / 60:.0f} of {secs / 60:.0f} min)')
    return max(0.0, 1 - sh / QUAL_HR_ZERO), note, sh


# Race rating (0-100): how a goal race (races.json → goals) went against its own plan, computed from the data.
RATE_PARTS = [("result", "result", 50), ("execution", "execution", 30), ("pacing", "pacing", 20)]
RATE_CONTROLLED = {"result": 40, "execution": 60}  # a controlled race ("controlled" in its target): keeping the plan weighs more
EST_YEARS = 2        # controlled-race estimate: trail races in this many years before it
CTRL_MARGIN = 5      # controlled-race estimate: run at (the plan's HR cap − this) on average
EST_TOL = 0.05       # controlled-race estimate: ± this around the computed time
RESULT_ZERO = 0.04   # result: finishing this much slower than the target's slow end scores 0
FADE_ZERO = 0.05     # pacing: a second half this much slower than the first scores 0 (road races without a per-km plan)
KM_SCALE_MAX = 0.05  # per-km splits of a race: scaled to the official distance when the GPS is within this much of it
SPLIT_FREE = 2       # execution: in the last N km of a per-km plan, running faster than planned costs nothing (the finish)


def _target_times(g):
    """(fastest, slowest) finish in seconds from goals[].target, e.g. "43:00–43:25 (B)" or "1:36–1:38" (h:mm for ≥ 21 km); None without one."""
    m = re.search(r"(\d+:\d\d(?::\d\d)?)\s*[–-]\s*(\d+:\d\d(?::\d\d)?)", g.get("target") or "")
    if not m:
        return None
    hm = (g.get("distance_km") or 0) >= 21
    sec = lambda t: parse_time(t) * (60 if hm and t.count(":") == 1 else 1)
    return sec(m.group(1)), sec(m.group(2))


def race_kms(run, km=None):
    """[[seconds, avg HR], …] per km of a race, the GPS distance scaled to the official one (`km`): watches read a little long,
    so the last splits would drift from the km signs. From the detailed recording (official_kms), else the watch's own splits."""
    return official_kms(run, km) or run.get("splits") or []


def official_kms(run, km):
    """race_kms from the cached stream, or the 15 s rep_trace where the cache isn't there; None when the recording is
    missing or its distance is more than KM_SCALE_MAX off."""
    f = CACHE_DIR / "streams" / f'{run.get("id")}.json.gz'
    end = run.get("elapsed_time")
    if f.exists():
        s = json.load(gzip.open(f))
        n = len(s.get("t") or [])
        tr = list(zip(s["t"], s.get("d") or [None] * n, s.get("hr") or [None] * n)) if n else []
    else:
        tr = run.get("rep_trace") or []
    tr = [x for x in tr if x[1] is not None and (not end or x[0] <= end)]  # the recording can go on past the finish
    if not km or len(tr) < 10 or abs(tr[-1][1] / 1000 / km - 1) > KM_SCALE_MAX:
        return None
    return scaled_kms([x[0] for x in tr], [x[1] for x in tr], [x[2] for x in tr], km, end)


def scaled_kms(t, d, hr, km, end=None):
    """Split a race's trace (seconds, metres, bpm) into `km` whole kilometres of equal measured length."""
    if end and end > t[-1] and end - t[-1] <= 15:  # the trace's last step
        t, d, hr = [*t, end], [*d, d[-1] + (d[-1] - d[-2]) / max(1, t[-1] - t[-2]) * (end - t[-1])], [*hr, hr[-1]]
    step, cuts, j = d[-1] / km, [t[0]], 1
    for k in range(1, int(km + 0.01) + 1):
        x = min(k * step, d[-1])
        while j < len(d) - 1 and d[j] < x:
            j += 1
        cuts.append(t[j - 1] + (t[j] - t[j - 1]) * ((x - d[j - 1]) / (d[j] - d[j - 1]) if d[j] > d[j - 1] else 1))
    out = []
    for a, b in zip(cuts, cuts[1:]):
        h = [y for x, y in zip(t, hr) if a <= x < b and y]
        out.append([b - a, round(st.mean(h)) if h else None])
    return out


def split_col(g):
    """The goal's column in its per-km plan: the letter named in the target ("(B)"), else the first."""
    letter = re.search(r"\((\w)\)", g.get("target") or "")
    return g["splits"]["head"].index(letter.group(1)) if letter and letter.group(1) in g["splits"]["head"] else 1


def _split_execution(g, run):
    """Per-km plan (goals[].splits, the column named in the target, e.g. "(B)"): each km's pace like a quality rep (± QUAL_TOL full,
    0 at QUAL_FAST_ZERO faster / QUAL_SLOW_ZERO slower; faster is free in the last SPLIT_FREE km), times its HR-cap factor when the
    plan's HR column has "≤ N" for that km. A km in splits.allowance ({"1": "start crowd"}) has time in its plan for something outside
    the runner: faster than planned costs nothing there, and neither does its HR cap, which went with the slower pace.
    (0..1, note or None, [per km: km, plan, got, kept 0..1, why, hr]) or None."""
    sp, km = g["splits"], race_kms(run, g.get("distance_km"))
    col, allow = split_col(g), sp.get("allowance") or {}
    hcol = sp["head"].index("HR") if "HR" in sp["head"] else None
    scores, off, rows = [], [], []
    n = len(sp["rows"])
    for i, row in enumerate(sp["rows"]):
        if i >= len(km) or not re.fullmatch(r"\d+:\d\d", row[col]):
            continue
        plan, got = parse_time(row[col]), km[i][0]
        f, why = 1.0, []
        free = allow.get(str(i + 1)) if got < plan - QUAL_TOL else None
        if free:
            why.append(f"the plan left time for it: {free}")
        elif got < plan - QUAL_TOL and i < n - SPLIT_FREE:
            f = max(0.0, 1 - (plan - QUAL_TOL - got) / QUAL_FAST_ZERO)
        elif got > plan + QUAL_TOL:
            f = max(0.0, 1 - (got - plan - QUAL_TOL) / QUAL_SLOW_ZERO)
        cap = re.match(r"≤ (\d+)", row[hcol]) if hcol is not None else None
        if cap and run.get("rep_trace") and not free:
            sh, _ = _cap_share(run["rep_trace"], int(cap.group(1)), km=i + 1)
            f *= max(0.0, 1 - sh / QUAL_HR_ZERO)
            if sh:
                why.append(f"HR over {cap.group(1)} for {sh:.0%} of it")
        scores.append(f)
        rows.append({"km": i + 1, "plan": plan, "got": got, "kept": f, "why": "; ".join(why), "free": bool(free)})
        if f < 1:
            off.append(f"km {i + 1} {pace(got)} vs {row[col]}")
    if not scores:
        return None
    return sum(scores) / len(scores), ("per-km plan: " + ", ".join(off)) if off else None, rows


def controlled_estimate(g):
    """Time range for a controlled trail race, from data before it only (no hindsight): planned effort-km (distance_km + gain_m /
    TRAIL_CLIMB_M) ÷ the median effort-km/h at TRAIL_REF_HR of the trail races in the EST_YEARS before, shifted to (cap − CTRL_MARGIN).
    (lo, hi, explanation) or None."""
    cap = re.search(r"HR ≤ (\d+)", g.get("target") or "")
    if not cap or not g.get("gain_m"):
        return None
    d = date.fromisoformat(g["date"])
    prior = [e["eff_ref"] for e in trail_efforts() if e["race"] and d - timedelta(days=365 * EST_YEARS) <= date.fromisoformat(e["date"]) < d]
    if len(prior) < 2:
        return None
    hr = int(cap.group(1)) - CTRL_MARGIN
    speed = st.median(prior) + (hr - TRAIL_REF_HR) / SLOPE * 3.6  # km/h
    ekm = g["distance_km"] + g["gain_m"] / TRAIL_CLIMB_M
    t = ekm / speed * 3600
    why = (f"{ekm / KM_PER_UNIT:.0f} {EFF_U} planned ÷ {speed / KM_PER_UNIT:.1f} {EFF_U}/h (median of {len(prior)} trail races at HR {TRAIL_REF_HR}, "
           f"{st.median(prior) / KM_PER_UNIT:.1f}, shifted to HR {hr})")
    return t * (1 - EST_TOL), t * (1 + EST_TOL), why


def race_session_txt(d: str):
    """The plan's race session text for that day (plan.json), or ""."""
    for w in PLAN["weeks"]:
        s0 = date.fromisoformat(w["start"])
        dd = date.fromisoformat(d)
        if s0 <= dd < s0 + timedelta(days=7):
            return " ".join(x["txt"] for x in w["days"].get(DAYS[(dd - s0).days], []) if x["t"] == "race")
    return ""


def race_rating(rc):
    """{score, parts[(label, points, out_of)], notes[]} for a race with a goal (races.json → goals, same date), else None.
    Result: finish vs the target's time range. Execution: the plan's HR cap and/or per-km plan. Pacing: second half vs first (road
    races without a per-km plan; trail terrain makes halves meaningless). Parts without data are left out and the rest rescaled."""
    g = next((g for g in RACES_DOC["goals"] if g["date"] == rc["date"]), None)
    run = next((r for r in RUNS if r["id"] == rc["id"]), None)
    if not g or not run:
        return None
    parts, notes = {}, []
    controlled = "controlled" in (g.get("target") or "").lower()
    t = parse_time(rc.get("official_time")) or run.get("elapsed_time")
    est = controlled_estimate(g) if controlled and not _target_times(g) else None
    if (tt := _target_times(g) or (est and est[:2])) and t:
        lo, hi = tt
        parts["result"] = 1.0 if t <= hi else max(0.0, 1 - (t / hi - 1) / RESULT_ZERO)
        if parts["result"] < 1:
            notes.append(f"finish {dur(t)} vs {'estimate' if est else 'target'} {dur(lo)}–{dur(hi)}")
    ex, kms = [], []
    if (q := race_execution(f'{g.get("target", "")} {race_session_txt(rc["date"])}', run)):
        ex.append(q[0])
        notes += [q[1].split("): ", 1)[-1]] if q[1] else []  # the race is known here: drop its name and day
    if g.get("splits") and (s := _split_execution(g, run)):
        ex.append(s[0])
        notes += [s[1]] if s[1] else []
        kms = s[2]
    if ex:
        parts["execution"] = sum(ex) / len(ex)
    km = [s[0] for s in run.get("splits") or []]
    if rc["kind"] == "road" and not g.get("splits") and len(km) >= 4:
        h = len(km) // 2
        first, second = sum(km[:h]) / h, sum(km[h:2 * h]) / h
        fade = second / first - 1
        parts["pacing"] = 1.0 if fade <= 0 else max(0.0, 1 - fade / FADE_ZERO)
        if fade > 0:
            notes.append(f"second half {fade:.0%} slower ({pace(first)} → {pace(second)}{PACE_U})")
    weights = RATE_CONTROLLED if controlled else {k: wt for k, _, wt in RATE_PARTS}
    have = [(k, n, weights[k]) for k, n, _ in RATE_PARTS if parts.get(k) is not None and k in weights]
    if not have:
        return None
    # parts that can't be measured count for nothing: the rest share the 100 points (e.g. execution alone = out of 100)
    tot = sum(wt for *_, wt in have)
    score = round(sum(parts[k] * wt for k, _, wt in have) / tot * 100)
    ex_pts = next((wt * 100 / tot for k, _, wt in have if k == "execution"), 0)
    for r in kms:  # points each km cost
        r["cost"] = ex_pts * (1 - r["kept"]) / len(kms) / len(ex)
    return {"id": rc["id"], "kms": kms, "score": score, "parts": [(n, round(parts[k] * wt * 100 / tot), round(wt * 100 / tot)) for k, n, wt in have], "notes": notes,
            "estimate": est}


RATING_LEGEND = (f'Race rating: 0–100, how a goal race went against its own plan (computed, never typed). '
                 f'Result ({RATE_PARTS[0][2]}): finish inside or faster than the target range = full, 0 at {RESULT_ZERO:.0%} slower. '
                 f'Execution ({RATE_PARTS[1][2]}): the plan\'s HR cap (0 at {QUAL_HR_ZERO:.0%} of the time above it; "on climbs" = '
                 f'{elev_txt(CLIMB_SEG, ".0f")} stretches rising ≥ {CLIMB_GRADE:.0%}) and, with a per-km plan, each km within ± {QUAL_TOL} s of it '
                 f'(0 at {QUAL_FAST_ZERO} s faster or {QUAL_SLOW_ZERO} s slower, faster free in the last {dist_txt(SPLIT_FREE)} and where the plan '
                 f'left time for something outside you, such as the crowd at the start). '
                 f'Pacing ({RATE_PARTS[2][2]}): road races without a per-km plan, second half vs first, 0 at {FADE_ZERO:.0%} slower. '
                 f'A controlled race ("controlled" in its target) is rated on execution {RATE_CONTROLLED["execution"]} and result {RATE_CONTROLLED["result"]}, '
                 f'its result against a time computed from earlier races only: planned {EFF_U} ÷ the median {EFF_U}/h at HR {TRAIL_REF_HR} of the trail races '
                 f'in the {EST_YEARS} years before, shifted to the HR cap − {CTRL_MARGIN}, ± {EST_TOL:.0%}. '
                 'Parts that can\'t be measured (no time target, a trail race\'s halves) count for nothing and the others share the 100 points: '
                 'a race rated on execution alone shows it out of 100.')


def signed(s):
    return f"{'+' if s > 0 else '−' if s < 0 else '±'}{abs(s)} s"


def rating_html(rt, link=True, kms=True):
    """The rating's summary: each part as a bar, then what cost points, km by km when the race had a per-km plan (`kms=False`: only
    which kms, where a table next to it has them)."""
    bars = "".join(f'<div class="rp"><span>{n.capitalize()}</span><i><u style="width:{p / w:.0%}"></u></i><b>{p}/{w}</b></div>' for n, p, w in rt["parts"])
    out = f'<div class="rt"><div class="rh"><b>Race rating {rt["score"]}</b> <span class="small">of 100</span></div>{bars}'
    other = [n for n in rt["notes"] if not n.startswith("per-km plan")]
    if other:
        out += "<ul>" + "".join(f"<li>{escape(n)}</li>" for n in other) + "</ul>"
    off = [r for r in rt["kms"] if r["cost"] >= 0.05 or r["free"]]
    if off and not kms:
        worst = [str(r["km"]) for r in off if r["cost"] >= 1]
        out += f'<p class="small">Most of it in km {", ".join(worst)}.</p>' if worst else ""
    elif off:
        out += ('<div class="rk"><b>Off the plan</b>' + "".join(
            f'<div><span>{km_name(r["km"])}</span><span>{dur(round(r["got"]))} <span class="small">plan {dur(r["plan"])}</span></span>'
            f'<b class="{"ok" if r["cost"] < 0.05 else "no"}">{"free" if r["cost"] < 0.05 else f"−{r["cost"]:.1f}"}</b>'
            + (f'<em>{escape(r["why"])}</em>' if r["why"] else "") + "</div>" for r in off) + "</div>")
    out += '<p class="small">' + (f'<a href="run.html#{rt["id"]}">Race page →</a> · ' if link else "") + '<a href="races.html#all-races">How it works</a></p>'
    return out + "</div>"


def km_name(k):
    return f"Km {k}"


def rating_badge(rt, link=True):
    """Race rating pill (All races table, race plan box, reviews' runs table, race pages): a click opens rating_html (POP_JS)."""
    if not rt:
        return "–"
    return (f'<button type="button" class="score st {score_cls(rt)}" aria-haspopup="dialog" aria-expanded="false" '
            f'title="{escape(parts_txt(rt))}" data-pop="{escape(rating_html(rt, link))}">{rt["score"]}</button>')
