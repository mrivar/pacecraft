"""fitness.html: pace at the reference HR, heart rate at fixed paces, drift, recovery between reps."""

import statistics as st
from collections import defaultdict
from datetime import date, timedelta
from html import escape

from config import LT1, RECENT_FROM, SEASON_START
from metrics import HRR_S, REP_HRR_SKIP
from config import REF_HR
from .no_runs import no_runs_box
from .common import DRIFT, HAS_HR, HEALTH, PACE_U, PERIODS, RUNS, RUNS_DOC, SERIES, UPDATED, V150_AIM, V150_BY, V150_NEED_MIN, box, breaks, by_period, card, day, details, dist_txt, dur, fdate, ms, pace, page, period_keys, period_of, period_start, RECENT_D, RECENT_TXT, rolling_median, run_link, run_sub, since_txt, slot, table, tiles, v150_est_points, v150_hlines, v150_now, v150_point, v150_points, v150_weekly, no_hr_box


# ══ fitness.html ═════════════════════════════════════════════════════════════

REP_HRR_FADE = 6       # last rep's drop this many bpm under the others' = it faded …
REP_HRR_JOG_FAST = 20  # … unless its jog was this many s/km faster than theirs, which alone lowers the drop


def rep_set_label(h):
    """'5 × 1 km' / '4 × 3\'' for a run's main set (metrics.py rep_recovery)."""
    m, sec = h["main_m"], h["main_s"]
    if min(sec % 60, 60 - sec % 60) <= 2:                     # timed reps (a structured workout's steps end on the minute)
        size = f"{round(sec / 60)}'"
    elif m >= 1000 and abs(m - round(m, -2)) <= 0.01 * m:
        size = f"{dist_txt(round(m, -2) / 1000, "g")}"
    else:
        size = f"{round(m, -1):.0f} m"
    return f'{h["main_n"]} × {size}'


def rep_hrr_fade(h):
    """(plain-words verdict on the last rep of the main set, css class), or None with under 3 reps: held, faded,
    or lower only because its jog was faster."""
    if "fade" not in h:
        return None
    f, j = h["fade"], h.get("fade_jog")
    if f <= -REP_HRR_FADE and j is not None and j <= -REP_HRR_JOG_FAST:
        return f"Lower ({f:+.0f}), but jogged faster", "small"
    if f <= -REP_HRR_FADE:
        return f"Faded on the last rep ({f:+.0f})", "st warn"
    return "Held up to the last rep", "st good"


def rep_hrr_cell(x):
    """'HR ↓26' for a quality run in the runs tables, with each rep's drop in the tooltip."""
    h = x.get("rep_hrr")
    if not h:
        return ""
    reps = ", ".join(f"{r[6]}" + (f" ({pace(r[7])} jog)" if r[7] else "") for r in h["reps"])
    return (f' <span class="small" title="HR drop in the {HRR_S} s after each rep (bpm): {escape(reps)}. '
            f'Main set {escape(rep_set_label(h))}: median {h["drop"]:.0f}. Details on Fitness → Recovery between reps">HR ↓{h["drop"]:.0f}</span>')


REP_KINDS = (("short", "Short reps (up to 400 m)"), ("km", "1 km to mile reps"), ("threshold", "Threshold reps (3–8')"))
JOG_WALK = 1200  # a recovery slower than 20:00/km was walked or stood: shown as such, not as a pace


def rep_kind(h):
    """Which kind of session a main set is, so drops are compared like with like: timed reps of 3' or more = threshold,
    800 m or more = 1 km / mile reps, else short reps."""
    sec = h["main_s"]
    if sec >= 170 and min(sec % 60, 60 - sec % 60) <= 2:
        return "threshold"
    return "km" if h["main_m"] >= 800 else "short"


def jog_txt(v):
    return "walk/stand" if v > JOG_WALK else pace(v)


def rep_hrr_series():
    """fitness.html chart: each session's median drop, one series per kind."""
    out = []
    for i, (k, label) in enumerate(REP_KINDS):
        pts = [{"x": ms(r["start_local"]), "y": r["rep_hrr"]["drop"], "title": r["name"], "sub": run_sub(r), "label": "median drop",
                "extra": [{"value": rep_set_label(r["rep_hrr"]), "label": "main set"}, {"value": f'{r["rep_hrr"]["peak"]:.0f} bpm', "label": "peak"}]}
               for r in RUNS if r.get("rep_hrr") and rep_kind(r["rep_hrr"]) == k]
        if pts:
            out.append({"name": label, "color": SERIES[i % len(SERIES)], "points": pts, "line": False, "dots": True, "r": 4})
    return out


REP_BAR_MAX = 40  # bpm at the top of a rep bar (taller drops are clipped)
REP_BAR_H = 36    # px


def rep_bars(main):
    """One bar per rep of the main set, its height = how far HR fell in the minute after it, on a 0–REP_BAR_MAX bpm scale
    with a dashed guide at 20 bpm; faint when that recovery was walked or stood (it reads higher). Hover = the rep's numbers."""
    w = max(3, min(12, 170 // max(len(main), 1)))
    bars = ""
    for i, x in enumerate(main, 1):
        _, sec, m, pc, peak, after, drop, jog = x
        hgt = max(2, round(min(max(drop, 0), REP_BAR_MAX) / REP_BAR_MAX * REP_BAR_H))
        walk = jog is not None and jog > JOG_WALK
        tip = (f"Rep {i}: {m} m at {pace(pc)}{PACE_U}. HR {peak} → {after} a minute later ({drop:+d} bpm)"
               + (f", recovery {jog_txt(jog)}" + ("" if walk else PACE_U) if jog else ""))
        bars += (f'<span title="{escape(tip)}" style="flex:none;width:{w}px;height:{hgt}px;background:var(--s1);border-radius:2px 2px 0 0;'
                 f'opacity:{0.4 if walk else 1}"></span>')
    return (f'<span class="hrr-bars" style="display:inline-flex;align-items:flex-end;gap:2px;height:{REP_BAR_H}px;padding:0 2px;min-width:{min(len(main) * (w + 2), 200)}px;'
            f'background:linear-gradient(to top,transparent calc(50% - 1px),var(--rule) calc(50% - 1px),var(--rule) 50%,transparent 50%);'
            f'border-bottom:1px solid var(--ink-3)">{bars}</span>')


def rep_hrr_section():
    """fitness.html → Recovery between reps: how far HR falls in the minute after each rep of a quality session (metrics.py rep_recovery),
    a chart of each session's median drop by kind, then one table per kind."""
    rs = [r for r in RUNS if r.get("rep_hrr")][::-1]
    if not rs:
        return ""
    nw = lambda x: f'<span style="white-space:nowrap">{x}</span>'  # keeps the table wide on phones: .tablewrap scrolls instead
    tables = ""
    for k, label in REP_KINDS:
        rows = []
        for r in (r for r in rs if rep_kind(r["rep_hrr"]) == k):
            h = r["rep_hrr"]
            main = [x for x in h["reps"] if x[0] in h["main"]]
            fade = rep_hrr_fade(h)
            sub = f'<br><span class="small">{rep_set_label(h)} at {pace(st.median(x[3] for x in main))}{PACE_U} · peak HR {h["peak"]:.0f}</span>'
            rows.append([f'<span style="display:inline-block;min-width:200px"><span class="small">{fdate(r["start_local"][:10], True)}</span><br>{run_link(r["id"], r["name"])}{sub}</span>',
                         f'<b class="hrr-n">{h["drop"]:.0f}</b>', rep_bars(main),
                         f'<span style="display:inline-block;min-width:130px"><span class="{fade[1]}">{fade[0]}</span></span>' if fade else '<span class="small">–</span>'])
        if rows:
            tables += f'<h3>{escape(label)}</h3>' + table(["Session", "Typical drop (bpm)", "Each rep", "Last rep"], rows, num_cols=(1,))
    skipped = "".join(f"<li>{escape(v)}</li>" for v in REP_HRR_SKIP.values())
    return (f'<h2 id="rep-recovery">Recovery between reps</h2>'
            f'<p class="sub">How far heart rate falls in the {HRR_S} s after each rep of a quality session, read from the watch\'s laps and the 1-second HR. '
            'A bigger drop at the same peak means a fitter heart; a last rep that drops clearly less than the others is a sign of fatigue. '
            + ('COROS keeps its own post-run HR recovery to its app (not in the MCP nor the FIT file), so this measures the recoveries inside the session instead.</p>'
               if HEALTH.get("fitness") else "Watches keep their post-run HR recovery to themselves, so this measures the recoveries inside the session instead.</p>")
            + card("c-hrr", "Median HR drop per session, by kind", f"Each dot is one session: the median drop over its main set. Compare dots of the same colour; higher = faster recovery. Hover for the set and peak HR.")
            + '<div class="card">' + tables + '</div>'
            + box("note", "Reading it", f'''<p><b>Typical drop</b>: how many beats HR falls in the first minute after a rep, the median of the session's main set. Higher = the heart settles faster.</p>
<p><b>Each rep</b>: one bar per rep, in order; taller = bigger drop, the dashed line is 20 bpm. Bars that stay level = you held up; bars shrinking at the end = fatigue building. A faint bar = that recovery was walked or stood, which reads higher. Hover a bar for its numbers.</p>
<p><b>Compare within one table only</b>: short reps peak lower and recover from less than 1 km or threshold reps. The drop also depends on how fast you jog the recovery: on 1 Dec the last rep dropped 15 vs 26 for the others, but its first minute was jogged at about 7:10/km instead of 8:00, so it counts as "jogged faster", not "faded" (a fade = {REP_HRR_FADE}+ bpm less with a similar jog).</p>
<p>Only sessions with the watch's laps (a structured workout or lap button){slot("fitness.html", "laps-note")}. Left out: <ul>{skipped}</ul></p>'''))


def fitness():
    what = f"Pace at {REF_HR} bpm, heart rate at fixed paces and drift on long runs over time."
    if not HAS_HR:
        return page("fitness.html", "Aerobic fitness", what, f'<h1>Aerobic fitness</h1><p class="lede">{what}</p>{no_hr_box() if RUNS else no_runs_box()}', {}, "", UPDATED, sources=False)
    end = date.fromisoformat(UPDATED)
    fit = HEALTH["fitness"] or {}

    # pace at the reference HR
    v150 = v150_points()
    v150_pts = [v150_point(x, y, r) for x, y, r in v150]
    roll = [{"x": x, "y": y} for x, y in rolling_median([(x, y) for x, y, _ in v150], days=120, min_n=4)]
    # the switch: runs too uneven for a steady value, estimated from 5-min sections (only this chart uses them)
    est = v150_est_points()
    est_pts = [{**v150_point(x, y, r), "label": f"pace at {REF_HR} bpm, estimated",
                "extra": [{"value": f'{r["v150_min"]:g} min', "label": f"steady near {REF_HR} bpm ({V150_NEED_MIN}+ needed)"}]} for x, y, r in est]
    roll_est = [{"x": x, "y": y} for x, y in rolling_median(sorted((x, y) for x, y, _ in v150 + est), days=120, min_n=4)] if est else []
    roll_now = v150_now(v150_weekly())
    gaps = [{"x0": ms(a.isoformat()), "x1": ms(b.isoformat()), "text": f"{n} d off" if n >= 60 else ""} for a, b, n in breaks(35) if b >= RECENT_D]
    def period_median(lo, hi):
        vals = [y for x, y, r in v150 if lo <= r["start_local"][:10] < hi]
        return st.median(vals) if len(vals) >= 3 else None
    pnow = period_median((end - timedelta(days=365)).isoformat(), "2100")

    # HR at fixed paces and pace at the reference HR, by season or year
    CURVE_SOLID_RUNS = 4  # cells with 2-3 runs are drawn hollow: at 4:00 they were race surges and 1 km reps (Dec 2026)
    ref = RUNS_DOC["ref_paces"]
    psec = {p: int(p.split(":")[0]) * 60 + int(p.split(":")[1]) for p in ref}
    palette = SERIES + ["var(--s5)", "var(--s6)"]
    curves, hap, aero_best = {}, {}, {}
    for mode, word in PERIODS:
        cells = defaultdict(list)
        for r in RUNS:
            for p, h in (r.get("hr_at_pace") or {}).items():
                cells[(period_of(day(r), mode), p)].append(h)
        keys = period_keys(mode, date(RECENT_D.year - 1, 1, 1) if RECENT_FROM else RECENT_D)  # the table: a year before recent_from
        recent = [k for k in keys if period_start(k, mode) >= period_start(period_of(RECENT_D, mode), mode)]  # the curves: from recent_from
        curves[mode] = [{"name": k, "color": palette[i % len(palette)], "dots": True, "label": True,
                         "points": [{"x": psec[p], "y": round(st.median(cells[(k, p)]), 1), "hollow": len(cells[(k, p)]) < CURVE_SOLID_RUNS,
                                     "extra": [{"value": f"{len(cells[(k, p)])} runs", "label": ""}]}
                                    for p in ref if len(cells[(k, p)]) >= 2]} for i, k in enumerate(recent)]
        hap[mode] = [[k] + [f"{st.median(cells[(k, p)]):.0f} <span class=small>({len(cells[(k, p)])})</span>" if cells[(k, p)] else "–" for p in ref] for k in keys]
        meds = {k: st.median(v) for k in recent if len(v := [y for x, y, r in v150 if period_of(day(r), mode) == k]) >= 3}
        k = min(meds, key=meds.get) if meds else None
        aero_best[mode] = (k, meds.get(k), st.median(cells[(k, "7:00")]) if k and cells[(k, "7:00")] else None, word)

    def best_txt(mode):
        k, p, h7, word = aero_best[mode]
        if not k:
            return ""
        return f"{k} was your best aerobic {word}: pace at {REF_HR} bpm ≈ {pace(p)}{PACE_U}" + (f" and 7:00/km cost about {h7:.0f} bpm" if h7 else "") + "."

    # decoupling of steady runs ≥ 55 min
    dec_runs = [r for r in RUNS if r.get("decoupling") is not None and not r.get("decoupling_rough") and (r.get("moving_time") or 0) >= 55 * 60
                and r["type"] != "race" and r["start_local"] >= DRIFT]
    dec = [{"x": ms(r["start_local"]), "y": r["decoupling"], "title": r["name"], "sub": run_sub(r), "label": "drift",
            "extra": [{"value": dur(r["moving_time"]), "label": "moving"}, {"value": f"{r.get('hr_med') or '–'} bpm", "label": "median HR"}]} for r in dec_runs]
    last_dec = dec_runs[-1] if dec_runs else None

    data = {"v150": v150_pts, "roll": roll, "est": est_pts, "rollEst": roll_est, "gaps": gaps, "curves": curves, "dec": dec, "hrr": rep_hrr_series()}
    slope = RUNS_DOC["hr_speed_slope"]
    if slope:
        trend = f"""<h2 id="v150">Pace at {REF_HR} bpm</h2>
<p class="sub">Pace you run at {REF_HR} bpm, estimated from steady segments of every easy or long run (flat, constant pace, after an 8-min warm-up), adjusted along your HR/speed slope of {slope:.0f} bpm per m/s.
Faster pace at the same HR = better aerobic fitness.{slot("fitness.html", "v150-sub")}</p>
{card("c-v150", f"Pace at {REF_HR} bpm over time", f"Since {RECENT_TXT}" + (" (earlier years have too few steady segments)" if RECENT_FROM else "") + ". Each dot is one easy or long run (intervals and tempo runs read too slow: their steady minutes are jogs after hard reps); the line is a 4-month rolling median, centred on each date" + (f" (last 60 days: <b>{pace(roll_now)}</b>)" if roll_now else "") + ". Shaded = breaks of 5+ weeks without running. Faster is up." + (f" <b>With estimates</b> adds {len(est)} runs whose pace was too uneven for a steady value (noisy GPS or a really uneven run), read from 5-min sections: hollow dots, and only in this chart." if est else ""))}
{box("note", "Reading it", f'''<p>{by_period(best_txt, "span")} {f"Over the last 12 months it's ≈ {pace(pnow)}{PACE_U}." if pnow else ""}</p>{slot("fitness.html", "v150-reading")}''')}

<h2>Heart rate at fixed paces</h2>
{card("c-curves", "Heart rate at fixed paces, by season or year", "Median HR on steady segments at each pace (±4.5%, adjusted to the exact pace). Lower and flatter is fitter. Only cells with 2+ runs are drawn; hollow dots = 2–3 runs, too few to read much into. Seasons run 1 Sep → 31 Aug; switch to calendar years at the top.",
      details("Table: median HR (number of runs)", by_period(lambda m: table([m.capitalize()] + ref, hap[m], num_cols=tuple(range(1, len(ref) + 1))))))}
{slot("fitness.html", "hr-at-pace")}
"""
    else:  # some heart rate, but not the runs the HR/speed slope takes (metrics.py → pooled_slope)
        trend = f"""<h2 id="v150">Pace at {REF_HR} bpm</h2>
{box("note", "Not enough runs with heart rate yet", f"<p>Pace at {REF_HR} bpm and heart rate at fixed paces need to know how your heart rate changes with speed, and that takes at least 8 steady runs with heart rate in the same year. They fill in by themselves.</p>")}
"""
    body = f"""
<h1>Aerobic fitness</h1>
<p class="lede">Is the engine getting better? Pace at a fixed heart rate, heart rate at fixed paces, and how much long runs drift.
These move slowly, so read the trend over weeks, not single runs. Race times, PRs{" and COROS's predictions" if fit else ""} are on <a href="races.html">Races</a>.</p>
{tiles([
    (f"Pace at {REF_HR} bpm", f"{pace(roll_now)}{PACE_U}" if roll_now else "–", "median of the last 60 days' easy runs" + (f" · aim ≈ {pace(V150_AIM)} by {V150_BY}" if V150_AIM else "")),
    ("Last 12 months", f"{pace(pnow)}{PACE_U}" if pnow else "–", f"median pace at {REF_HR} bpm"),
    ("Best aerobic " + by_period(lambda m: m, "span"), by_period(lambda m: f"{pace(aero_best[m][1])}{PACE_U}" if aero_best[m][0] else "–", "span"),
     by_period(lambda m: (f"{aero_best[m][0]} · " if aero_best[m][0] else "") + f"pace at {REF_HR} bpm", "span")),
    ("Drift, last long run", f"{last_dec['decoupling']:.1f}%" if last_dec else "–",
     f"{last_dec['start_local'][:10]} · under 5% = aerobic" if last_dec else "no steady run of 55'+ yet"),
    *([("COROS VO₂max", str(fit.get("vo2max", "–")), f"threshold pace {fit.get('threshold_pace', '–')}/km")] if fit else []),
])}

{trend}
<h2>Drift on long runs</h2>
<p class="sub">How much speed-per-heartbeat falls from the first to the second half of a steady run (after a 10-min warm-up, strides left out). Under 5% means the run stayed within your aerobic base.{slot("fitness.html", "drift-sub")}</p>
{card("c-dec", "Drift on steady runs of 55 min or more", f"Since {since_txt(DRIFT)}, races excluded. Runs under 30 min of measured time are left out (too short to read).") if dec else
  box("note", "No steady run of 55 min or more yet", "<p>Drift fills in with your first steady run (easy or long, not a race or intervals) of 55 minutes or more with heart rate, one dot per run.</p>")}
{rep_hrr_section()}
"""
    script = r"""
if($('#c-v150'))(function(){const root=$('#c-v150'),gap=120*86400000,run={name:'Run',color:'var(--s1)',points:DATA.v150,line:false,dots:true,r:3.5,dotOpacity:.55},
    med={name:'Rolling median',color:'var(--s2)',points:DATA.roll,gap,noTip:true};
  const o={height:300,x:{type:'time'},y:{fmt:'pace',invert:true,title:'min/km at $REF bpm'},bands:DATA.gaps,hlines:$AIM,series:[run,med]};
  if(DATA.est.length){  // same axes in both views, so the switch shows only what the estimates change
    const all=DATA.v150.concat(DATA.est),xs=all.map(p=>p.x),ys=all.map(p=>p.y).concat(o.hlines.map(h=>h.y)),pad=(Math.max(...ys)-Math.min(...ys))*.06||1;
    o.x.min=Math.min(...xs);o.x.max=Math.max(...xs);o.y.min=Math.min(...ys)-pad;o.y.max=Math.max(...ys)+pad}
  lineChart(root,o);
  if(DATA.est.length)toggle(root,[{label:'Measured runs',value:0,on:true},{label:'With estimates',value:1}],on=>{
    o.series=on?[run,{name:'Estimated run',color:'var(--s1)',points:DATA.est,line:false,dots:true,r:3.5,hollow:true},
      {name:'Rolling median, with estimates',color:'var(--s2)',points:DATA.rollEst,gap,noTip:true},{...med,name:'Measured runs only',opacity:.35,back:true}]:[run,med];root._redraw()})})();
if($('#c-curves'))onPeriod(p=>fresh($('#c-curves'),h=>lineChart(h,{height:280,x:{fmt:'pace',ticks:[420,390,360,330,300,270,240],min:425,max:235},y:{fmt:'bpm',title:'bpm'},
  series:DATA.curves[p],mr:56,hlines:[{y:$LT1,text:'LT1 ≈ $LT1'}]})));
lineChart($('#c-dec'),{height:240,x:{type:'time'},y:{fmt:'pct1',title:'drift'},series:[{name:'Steady run',color:'var(--s1)',points:DATA.dec,line:false,dots:true}],
  hlines:[{y:5,text:'5% guideline'},{y:0,text:''}]});
if($('#c-hrr'))lineChart($('#c-hrr'),{height:240,x:{type:'time'},y:{title:'bpm drop in 60 s'},series:DATA.hrr});
""".replace("$REF", str(REF_HR)).replace("$AIM", v150_hlines()).replace("$LT1", str(LT1))
    return page("fitness.html", "Aerobic fitness", what, body, data, script, UPDATED, periods=True)
