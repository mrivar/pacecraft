"""load.html: load balance (28-day mix vs the phase targets), weekly and monthly load, time per HR zone."""

import json
import statistics as st
from collections import defaultdict
from datetime import date, datetime, timedelta
from html import escape

from config import MODULES, LT1, RECENT_FROM, LTHR, ZONES_COMPARE, ZONES_COMPARE_LABEL, ZONES_COMPARE_NOTE, ZONES_NOTE
from phases import MARGIN, fine_range
from .weeks import SPIKE_DAYS, SPIKE_OVER, planned_spikes, run_spikes, spike_pct
from .no_runs import no_runs_box
from .common import DATA, HAS_HR, TEAM, team_txt, RECENT, RECENT_D, RECENT_TXT, HEALTH, OTHER, PACE_U, PERIODS, PHASES, PLAN, RUNS, RUNS_AND, RUNS_PLUS, RUN_TYPES, UPDATED, ZONE_COLOURS, ZONE_NAMES, box, by_period, card, day, details, ms, no_hr_box, pace, page, period_of, table, tiles, when_txt, win_panes, win_toggle, zone_rows


# ══ load.html: intensity section ═════════════════════════════════════════════

def intensity():
    """Time per HR zone (monthly, by type of run) and the zone definitions: (html, data, script) for load.html; empty
    without a run with HR (only team sports have it)."""
    if not HAS_HR:
        return "", {}, ""
    end = date.fromisoformat(UPDATED)
    months = []
    y, m = end.year - 2, end.month + 1
    while (y, m) <= (end.year, end.month):
        if m > 12:
            y, m = y + 1, 1
            continue
        months.append((y, m))
        m += 1
    def monthly(key):
        vals = [[0.0] * len(months) for _ in range(5)]
        for r in RUNS:
            if r["type"] == "race" or not r.get(key):
                continue
            d = day(r)
            if (d.year, d.month) in months:
                i = months.index((d.year, d.month))
                for z in range(5):
                    vals[z][i] += r[key][z] / 3600
        return [[round(v, 2) for v in row] for row in vals]
    month_cats = [{"key": f"{y}-{m:02d}", "label": date(y, m, 1).strftime("%b") + (f" {str(y)[2:]}" if m == 1 or (y, m) == months[0] else ""),
                   "title": date(y, m, 1).strftime("%B %Y")} for y, m in months]

    last12 = [r for r in RUNS if day(r) >= end - timedelta(days=365) and r.get("zones")]
    def share(rs, key="zones"):
        z = [sum(r[key][i] for r in rs) for i in range(5)]
        t = sum(z) or 1
        return [100 * v / t for v in z], sum(z) / 3600
    def type_rows(runs):
        out = []
        for ty, label, _ in RUN_TYPES:
            rs = [r for r in runs if r["type"] == ty]
            if not rs:
                continue
            sh, hours = share(rs)
            hrs = [r["hr_med"] for r in rs if r.get("hr_med")]
            out.append([label, str(len(rs)), f"{hours:.0f} h", f"{sh[0]:.0f}%", f"{sh[1]:.0f}%", f"{sh[2] + sh[3] + sh[4]:.0f}%",
                        f"{st.median(hrs):.0f}" if hrs else "–"])
        return out
    nonrace12 = [r for r in last12 if r["type"] != "race"]
    sh_new, h12 = share(nonrace12)
    sh_old, _ = share(nonrace12, "zones_strava")
    easyish = [r for r in last12 if r["type"] in ("easy", "steady", "long") and r.get("hr_med")]
    z2 = [r for r in easyish if "z2" in r["name"].lower() or "easy" in r["name"].lower()]
    z2_ok = [r for r in z2 if r["hr_med"] <= LT1]
    z2_note = ("Runs you named Easy/Z2 that stayed below it: " + ", ".join(
        f"{r['start_local'][:10]} ({pace(r['moving_time'] / r['distance'] * 1000)}{PACE_U}, median {r['hr_med']} bpm)" for r in z2_ok[-4:])
        + ". That's what easy should look like.") if z2_ok else ""

    # the same table and count over a longer window, from recent_from (older HR too noisy)
    since_rec = [r for r in RUNS if r["start_local"] >= RECENT and r.get("zones")]
    rk = str(RECENT_D.year)  # the window's key in the page
    def type_pane(runs, span):
        if not runs:
            none = f'<p class="small">{span}: no runs with heart rate.</p>'
            return none, none
        nonrace = [r for r in runs if r["type"] != "race"]
        sh, hours = share(nonrace)
        easy_ = [r for r in runs if r["type"] in ("easy", "steady", "long") and r.get("hr_med")]
        n_above = sum(1 for r in easy_ if r["hr_med"] > LT1)
        return (table(["Type", "Runs", "Time", "Z1", "Z2", "Z3–Z5", "Median HR"], type_rows(runs), num_cols=(1, 2, 3, 4, 5, 6))
                + f'<p class="small">{span}: non-race running {hours:.0f} h, <b>{sh[0]:.0f}%</b> in Z1.</p>',
                f'<p><b>{n_above} of {len(easy_)}</b> easy and long runs {span.lower()} had a median HR above {LT1} bpm, above your estimated aerobic threshold.</p>')
    panes = {"12m": type_pane(last12, "In the last 12 months"), rk: type_pane(since_rec, f"Since {RECENT_TXT}")}
    type_win = [("12m", "Last 12 months", panes["12m"][0]), (rk, f"Since {RECENT_TXT}", panes[rk][0])]
    easy_win = [("12m", "Last 12 months", panes["12m"][1]), (rk, f"Since {RECENT_TXT}", panes[rk][1])]

    year_txt = (f"""Last 12 months, non-race running ({h12:.0f} h): <b>{sh_new[0]:.0f}%</b> below your aerobic threshold (Z1 &lt; {LT1 + 1} bpm) with the proposed zones,
{sh_old[0] + sh_old[1]:.0f}% in {ZONES_COMPARE_LABEL} Z1–Z2.""" if nonrace12 else "No runs with heart rate in the last 12 months.")
    html = f"""
<h2>Intensity: time per heart-rate zone</h2>
<p class="sub">The load mix above weighs each minute by how hard it is; this counts plain minutes, the way the ~80% easy guideline does.
{year_txt}</p>
{card("c-zones", "Share of monthly running time per HR zone", "Non-race runs, last 24 months. Hover a column for hours per zone.")}
<div class="card"><h3>By type of run</h3><p class="desc">Type from the run name plus a few hand overrides; easy vs steady from heart rate (definitions on <a href="history.html">History</a>). Since {RECENT_TXT} shows whether the last year is new or the usual pattern{"; earlier HR data is too noisy" if RECENT_FROM else ""}.</p>
<div id="w-types"></div>{win_panes("types", type_win)}</div>
{box("tip", "Easy runs that weren't", win_panes("types", easy_win) + (f"<p>{z2_note}</p>" if z2_note else ""))}
<div class="card"><h3>Zone definitions</h3><p class="desc">Proposed zones from your own data (<a href="#sources">Friel</a> running zones anchored on LTHR ≈ {LTHR} bpm).{f' {ZONES_COMPARE_LABEL} zones are {ZONES_COMPARE_NOTE}.' if ZONES_COMPARE else ''}</p>
{table(["Zone", "Proposed (bpm)"] + ([f"{ZONES_COMPARE_LABEL} (bpm)"] if ZONES_COMPARE else []) + ["Use"], zone_rows())}
{f'<p class="small">{ZONES_NOTE}</p>' if ZONES_NOTE else ""}</div>
"""
    data = {"months": month_cats, "zonesNew": monthly("zones"), "zonesOld": monthly("zones_strava"),
            "zoneNames": ZONE_NAMES, "zoneNamesNew": ZONE_NAMES, "zoneColours": ZONE_COLOURS}
    script = r"""
const zs=key=>DATA.zoneNames.map((n,i)=>({name:n,color:DATA.zoneColours[i],values:DATA[key][i]}));
const zr=$('#c-zones');const drawZ=key=>barChart(zr,{height:260,cats:DATA.months,series:zs(key),pct:true,y:{fmt:'h'}});
toggle(zr,[{label:'Proposed zones',value:'zonesNew'},{label:'$CMP zones',value:'zonesOld'}],k=>{DATA.zoneNames=k==='zonesNew'?
  DATA.zoneNamesNew:['Z1 <140','Z2 140–153','Z3 154–167','Z4 168–182','Z5 ≥183'];drawZ(k)});
drawZ('zonesNew');
""".replace("$CMP", ZONES_COMPARE_LABEL) + win_toggle("types", type_win)
    return html, data, script


# ══ load.html ════════════════════════════════════════════════════════════════

# ── load balance ─────────────────────────────────────────────────────────────

BUCKETS = [("low", "Low aerobic", "var(--z1)"), ("high", "High aerobic", "var(--z3)"), ("anaerobic", "Anaerobic", "var(--z5)")]
LB_PANES = []  # the load-mix window panes, filled by load_balance() and reused by the overview card


def load_events():
    """(date, name, kind, split, coros) for every run and team-sport session (config.json → sports.load) with a load."""
    ev = [(day(r), r["name"], r["type"], r["load_split"], r.get("coros")) for r in RUNS if r.get("load_split")]
    ev += [(date.fromisoformat(a["start_local"][:10]), f'{TEAM[a["sport"]]["emoji"]} {TEAM[a["sport"]]["label"]}' if a["sport"] in TEAM else a["sport"].capitalize(),
            a["sport"], a["load_split"], a.get("coros")) for a in OTHER if a.get("load_split")]
    return sorted(ev, key=lambda e: e[0])


def load_scale(ev):
    """COROS load units per TRIMP point (median over matched activities), so numbers read like the watch."""
    ratios = [e[4]["load"] / sum(e[3]) for e in ev if e[4] and e[4].get("load") and sum(e[3]) > 0]
    return st.median(ratios) if len(ratios) >= 5 else 1.0


def lb_bullet(targets, key, name, color, v, status=""):
    """One load-balance bar: actual share v (%) against the phase's target band. With its status (phases.py → Phase.status;
    none when it isn't judged) a word by the number, and the margin on the side the bar ends in when that's why it's close."""
    (lo, hi), (f_lo, f_hi) = targets[key], fine_range(key, targets[key])
    side, a, b = {"near_short": ("lo", f_lo, lo), "near_over": ("hi", hi, f_hi)}.get(status, ("", 0, 0))
    strip = f'<div class="fine {side}" style="left:{a}%;width:{b - a}%"></div>' if side else ""
    word = f' <small class="{"off" if status in OFF else "near"}">{BAR_WORD[status]}</small>' if status in BAR_WORD else ""
    return (f'<div class="bullet"><span class="nm">{name}</span><div class="tr" title="{name}: {v:.0f}% of load (target {lo}–{hi}%, fine from {f_lo} to {f_hi}%)">'
            f'{strip}<div class="band" style="left:{lo}%;width:{hi - lo}%"></div><div class="bar" style="width:{max(v, 0.6):.1f}%;background:{color}"></div></div>'
            f'<span class="v">{v:.0f}%{word}</span></div>')


def mix_bars(targets, shares, status=None):
    """The load-mix bars (low / high aerobic / anaerobic share vs target band), on load.html and the overview. shares: % per bucket in BUCKETS order; status: each bucket's, only for the mix that gets the verdict."""
    return ('<div class="bullets">' + "".join(lb_bullet(targets, key, nm, c, v, (status or {}).get(key, "")) for (key, nm, c), v in zip(BUCKETS, shares))
            + '<div class="axis"><span></span><div><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div><span></span></div></div>')


BAR_WORD = {"near_short": "close", "near_over": "close", "short": "low", "over": "high"}
MIX_ARROW = {"short": "↓", "over": "↑", "near_short": "↓", "near_over": "↑"}
NEAR_TXT = {"near_short": "a little low", "near_over": "a little high"}
OFF = ("short", "over")  # the statuses that are flagged; near_… is close enough to the target (phases.py → Phase.status)


def mix_cls(status, low_sample=False):
    """Dot colour of a load mix: green when every bucket is inside the phase band or close to it, amber with one off (or few activities), red with more; none when it isn't judged."""
    if not status:
        return ""
    off = sum(1 for x in status.values() if x in OFF)
    return "warn" if low_sample else "good" if not off else "warn" if off == 1 else "bad"


def mix_txt(shares, status, pct=True):
    """'69↑ / 20↓ / 11%': low / high aerobic / anaerobic share, an arrow on the buckets outside the phase band, bold when by more than the margin."""
    def one(k):
        s = status.get(k, "ok")
        txt = f"{shares[k]:.0f}{MIX_ARROW.get(s, '')}"
        return f"<b>{txt}</b>" if s in OFF else txt
    return " / ".join(one(k) for k, _, _ in BUCKETS) + ("%" if pct else "")


def mix_cell(shares, status, low_sample=False):
    """Load mix for a table cell, with its dot; hover names what is off."""
    off = mix_off(status)
    tip = (off or ("all three inside the phase's band" if status else "not judged: a taper or recovery week")) + (" · few activities" if low_sample else "")
    return (f'<span class="st {mix_cls(status, low_sample)}" title="{escape(tip)}">{mix_txt(shares, status, pct=False)}</span>'
            + (' <span class="small">few</span>' if low_sample else ""))


def mix_off(status):
    """'low aerobic over, high aerobic a little low' or '' when balanced."""
    return ", ".join(f"{BUCKET_NAME[k].lower()} {NEAR_TXT.get(s, s)}" for k, s in status.items() if s != "ok")


def window_split(ev, end: date, days: int):
    s = [0.0, 0.0, 0.0]
    for e in ev:
        if end - timedelta(days=days) < e[0] <= end:
            s = [a + b for a, b in zip(s, e[3])]
    return s


def spikes_doc(today):
    """load.json → spikes, for the run review: runs of the last 28 days and planned runs of the next 8 weeks that are more
    than SPIKE_OVER longer than the longest run of the previous SPIKE_DAYS days (docs/metrics.md → Spikes)."""
    pct = spike_pct
    sp = run_spikes()
    recent = [{"date": day(r).isoformat(), "name": r.get("name"), "km": round(sp[r["id"]][0], 1), "ref_km": round(sp[r["id"]][1], 1),
               "pct": pct(*sp[r["id"]])} for r in RUNS if r["id"] in sp and day(r) > today - timedelta(days=28)]
    planned = [{"date": d.isoformat(), "session": x["t"], "txt": x["txt"], "km": km, "ref_km": round(ref, 1), "pct": pct(km, ref)}
               for d, x, km, ref in planned_spikes() if d <= today + timedelta(weeks=8)]
    return {"rule": f"> {SPIKE_OVER:.0%} longer than the longest run of the previous {SPIKE_DAYS} days", "recent": recent, "planned": planned}


NO_MIX = "No activity with heart rate in the last 28 days, so there is no load mix to judge."


def not_judged(week):
    """Why a taper or recovery week gets no verdict (phases.py → UNJUDGED_WEEKS)."""
    return (f"This is a {week} week, so the mix isn't judged: the last 28 days are mostly the training before it. "
            + ("What counts now is that the volume drops and a little fast work stays." if week == "taper" else "What counts now is that the easy runs are easy."))


def write_load(doc):
    (DATA / "load.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1))


def no_load_doc():
    """load.json when nothing has a load: the same keys, with nulls where a number would be a guess. The spikes need no HR."""
    today = max(date.today(), date.fromisoformat(UPDATED))
    phase = PHASES.on(today)
    return {"generated": datetime.now().strftime("%Y-%m-%dT%H:%M"), "as_of": today.isoformat(), "phase": phase.key, "week_kind": phase.week, "targets": phase.targets, "margin": MARGIN,
            "scale_coros_per_trimp": None, "last_28d": {"load": None, "activities": 0, "low_sample": True, "share_pct": None, "status": {}},
            "prev_28d_load": None, "last_7d": {"load": None, "share_pct": None}, "verdict": None, "reason": NO_MIX, "advice": [],
            "weeks": [], "spikes": spikes_doc(today)}


def load_balance():
    """Garmin-style 'training load focus' with personal thresholds and plan-phase targets."""
    ev = load_events()
    k = load_scale(ev)
    today = max(date.today(), date.fromisoformat(UPDATED))
    phase = PHASES.on(today)
    targets = phase.targets
    s28, s7, prev28 = window_split(ev, today, 28), window_split(ev, today, 7), window_split(ev, today - timedelta(days=28), 28)
    measured = sum(s28) > 0  # no load in the window (a break, or runs without HR): there's no mix to judge
    judged = measured and not phase.week
    reason = NO_MIX if not measured else not_judged(phase.week) if phase.week else None
    t28 = sum(s28) or 1
    pct = [100 * x / t28 for x in s28]

    status = {}
    for (key, name, _), v in zip(BUCKETS, pct) if judged else ():
        status[key] = phase.status(key, v)
    advice = {
        ("low", "short"): "Too little easy running: keep easy and long runs under {lt1} bpm (walk the hills if needed) before adding any quality.",
        ("high", "over"): "Most load sits between LT1 and threshold (\"grey zone\"). Slow the easy runs down; that is where the missing low-aerobic load comes from.",
        ("anaerobic", "over"): "More anaerobic work than this phase needs: cut the next repeats/quality session to ~2/3 until it's back in range" + (f" ({team_txt(sep=' and ')} count{'s' if len(TEAM) == 1 else ''})" if TEAM else "") + ". Strides stay: they cost almost nothing and keep the speed.",
        ("anaerobic", "short"): "The phase calls for some fast work: keep the quality session (repeats or threshold) in the plan.",
        ("high", "short"): "Little tempo/threshold work for this phase: make sure the quality session is done at the planned intensity.",
        ("low", "over"): "Almost everything is easy: fine in base, but this phase wants a bit more quality.",
    }
    n28 = sum(1 for e in ev if today - timedelta(days=28) < e[0] <= today)
    issues = [(key, st_) for key, st_ in status.items() if st_ in OFF]
    near = [(key, st_) for key, st_ in status.items() if st_ in NEAR_TXT]
    msgs = [advice[i].format(lt1=LT1) for i in issues if i in advice]
    phase_name, base_low = phase.name, PHASES.get("base").targets["low"][0]
    if not judged:
        verdict = None
    elif near and not issues:
        verdict = "Close to target, " + ", ".join(f"{BUCKET_NAME[key].lower()} {NEAR_TXT[st_]} ({pct[BUCKET_I[key]]:.0f}% vs {targets[key][0]}–{targets[key][1]}%)" for key, st_ in near) + "."
    elif not issues:
        verdict = f"Balanced for the {phase_name.lower()} phase."
    else:
        names = {"low": "low aerobic", "high": "high aerobic", "anaerobic": "anaerobic"}
        verdict = "; ".join(f"{names[key]} {st_} ({pct[[b[0] for b in BUCKETS].index(key)]:.0f}% vs {targets[key][0]}–{targets[key][1]}%)" for key, st_ in issues)
        verdict = verdict[0].upper() + verdict[1:] + "."
    low_sample = n28 < 6
    if low_sample and judged:
        msgs.insert(0, f"Only {n28} activit{'y' if n28 == 1 else 'ies'} in the last 28 days, so one session moves the mix a lot. Read this as a direction, not a measurement, until there are 6+.")

    # weekly buckets, last 26 weeks + the current one
    monday = today - timedelta(days=today.weekday())
    weeks = [monday - timedelta(weeks=i) for i in range(26, -1, -1)]
    wk = {w: [0.0, 0.0, 0.0] for w in weeks}
    for e in ev:
        m = e[0] - timedelta(days=e[0].weekday())
        if m in wk:
            wk[m] = [a + b for a, b in zip(wk[m], e[3])]
    weekly = {"cats": [{"key": w.isoformat(), "label": w.strftime("%-d %b") if w.day <= 7 else "", "title": "Week of " + w.strftime("%-d %b %Y")} for w in weeks],
              "series": [{"name": n, "color": c, "values": [round(wk[w][i] * k) for w in weeks]} for i, (_, n, c) in enumerate(BUCKETS)]}

    # monthly mix since recent_from (calendar months)
    mon = defaultdict(lambda: [0.0, 0.0, 0.0])
    for e in ev:
        if e[0] >= RECENT_D:
            mon[(e[0].year, e[0].month)] = [a + b for a, b in zip(mon[(e[0].year, e[0].month)], e[3])]
    months = []
    y, m = RECENT_D.year, RECENT_D.month
    while (y, m) <= (today.year, today.month):
        months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    monthly = {"cats": [{"key": f"{y}-{m:02d}", "label": str(y) if m == 1 else "", "title": date(y, m, 1).strftime("%B %Y") + (f" · load {round(sum(mon[(y, m)]) * k)}" if mon[(y, m)] != [0, 0, 0] else " · no runs")} for y, m in months],
               "series": [{"name": n, "color": c, "values": [round(mon[ym][i] * k) for ym in months]} for i, (_, n, c) in enumerate(BUCKETS)]}
    # low-aerobic share per season / year, from recent_from
    low_by = {}
    for mode, _ in PERIODS:
        yr = defaultdict(lambda: [0.0, 0.0, 0.0])
        for e in ev:
            if e[0] >= RECENT_D:
                yr[period_of(e[0], mode)] = [a + b for a, b in zip(yr[period_of(e[0], mode)], e[3])]
        low_by[mode] = [100 * v[0] / sum(v) for v in yr.values() if sum(v)]

    # model vs watch
    cmp_pts = [{"x": e[4]["load"], "y": round(sum(e[3]) * k), "title": e[1], "sub": f"{when_txt(e[0])} · COROS {e[4]['load']}", "label": "our load",
                "extra": [{"value": f"{e[4]['aerobic_te']:.1f} / {e[4]['anaerobic_te']:.1f}", "label": "COROS aerobic / anaerobic TE"}]}
               for e in ev if e[4] and e[4].get("load")]
    cmp_from = min((e[0] for e in ev if e[4] and e[4].get("load")), default=today).strftime("%B %Y")
    watch = bool(cmp_pts)  # the watch's own loads (COROS training effect snapshots): without them, plain TRIMP
    corr = st.correlation([p["x"] for p in cmp_pts], [p["y"] for p in cmp_pts]) if len(cmp_pts) >= 5 else None

    # activity table, last 8 weeks
    def act_row(e):
        t = sum(e[3]) or 1
        c = e[4] or {}
        return [e[0].isoformat(), escape(e[1]), str(round(t * k)),
                " / ".join(f"{100 * x / t:.0f}" for x in e[3]),
                str(c.get("load", "–")), f"{c['aerobic_te']:.1f} / {c['anaerobic_te']:.1f}" if c else "–", escape(c.get("focus", "–"))]
    rows = [act_row(e) for e in reversed(ev) if e[0] > today - timedelta(weeks=8)]
    older = [act_row(e) for e in reversed(ev) if RECENT_D <= e[0] <= today - timedelta(weeks=8)]
    act_cols = ["Date", "Activity", "Load", "Low / high / anaerobic %", "COROS load", "COROS TE aer / anaer", "COROS focus"]
    if not watch:  # no watch loads: the COROS columns go
        act_cols, rows, older = act_cols[:4], [r[:4] for r in rows], [r[:4] for r in older]
    cmp_html = details("How well does this match the watch?", card("c-lcmp", "Our load vs COROS training load", f"x: COROS training load · y: our load (rescaled). Dashed line = same value. {len(cmp_pts)} activities since {cmp_from}. Correlation r = {corr:.2f} (scale: 1 TRIMP point ≈ {k:.2f} COROS units). The bucket split agrees less (anaerobic r ≈ 0.57): COROS's anaerobic TE also rises on long hard runs like a half marathon, and our pace rule misses hill repeats, where pace is slow but effort is high." if corr else "")) if watch else ""

    # bullets: actual share vs target band
    def bullets(split, n, label, status=None):
        t = sum(split)
        if not t:
            return f'<p class="small">{label}: no activities with heart rate.</p>'
        out = mix_bars(targets, [100 * x / t for x in split], status)
        note = " · few activities, read as a direction" if n < 6 else ""
        return out + f'<p class="small">{label}: {n} activit{"y" if n == 1 else "ies"}, load {round(t * k):,}{note}.</p>'

    # same bars over longer windows (HR/GPS before recent_from gives odd mixes)
    def window(days):
        return window_split(ev, today, days), sum(1 for e in ev if today - timedelta(days=days) < e[0] <= today)
    since_days, rk = (today - RECENT_D).days + 1, str(RECENT_D.year)
    lb_win = [("7", "Last 7 days", bullets(*window(7), "Last 7 days")),
              ("28", "Last 28 days", bullets(s28, n28, "Last 28 days", None if low_sample else status)),
              ("84", "Last 12 weeks", bullets(*window(84), "Last 12 weeks")),
              (rk, f"Since {RECENT_TXT}", bullets(*window(since_days), f"Since {RECENT_TXT}"))]
    LB_PANES[:] = lb_win

    doc = {"generated": datetime.now().strftime("%Y-%m-%dT%H:%M"), "as_of": today.isoformat(), "phase": phase.key, "week_kind": phase.week,
           "targets": targets, "margin": MARGIN, "scale_coros_per_trimp": round(k, 2),
           "last_28d": {"load": round(t28 * k) if sum(s28) else 0, "activities": n28, "low_sample": low_sample, "share_pct": {b[0]: round(v, 1) for b, v in zip(BUCKETS, pct)} if measured else None,
                        "status": status},
           "prev_28d_load": round(sum(prev28) * k), "last_7d": {"load": round(sum(s7) * k), "share_pct": {b[0]: round(100 * x / (sum(s7) or 1), 1) for b, x in zip(BUCKETS, s7)}},
           "verdict": verdict, **({"reason": reason} if reason else {}), "advice": msgs,
           "weeks": [{"week": w.isoformat(), "load": round(sum(wk[w]) * k), "split": [round(x * k) for x in wk[w]]} for w in weeks[-8:]],
           "spikes": spikes_doc(today)}
    write_load(doc)

    pct_txt = [f"{v:.0f}%" if measured else "–" for v in pct]
    verdict_box = (box("tip" if not issues else "warn", "Verdict (last 28 days): " + verdict, "".join(f"<p>{escape(m)}</p>" for m in msgs) or ("<p>Close enough: nothing to change.</p>" if near else "<p>Keep the current mix.</p>"))
                   if judged else box("note", "No verdict for the last 28 days", f"<p>{reason}</p>"))
    html = f"""
<h2 id="load-balance">Load balance</h2>
<p class="sub">{"COROS rates each activity (aerobic / anaerobic training effect) but never adds them up. " if watch else ""}This does what Garmin's <i>training load focus</i> does, with your own thresholds:
every 5 s of heart rate adds load (<a href="#sources">Banister TRIMP</a>{", rescaled to COROS units" if watch else ""}) to one of three buckets. <b>Low aerobic</b>: HR ≤ {LT1} (below LT1). <b>High aerobic</b>: {LT1}–{LTHR}.
<b>Anaerobic</b>: faster than threshold pace, or HR ≥ {LTHR} at threshold pace (HR above {LTHR} on a slow, hot run is drift, not anaerobic work). {RUNS_AND} count.</p>
{tiles([
    ("28-day load", f"{round(t28 * k) if sum(s28) else 0}", f"{n28} activities · previous 28 days {round(sum(prev28) * k)}"),
    ("Low aerobic", pct_txt[0], f"target {targets['low'][0]}–{targets['low'][1]}%"),
    ("High aerobic", pct_txt[1], f"target {targets['high'][0]}–{targets['high'][1]}%"),
    ("Anaerobic", pct_txt[2], f"target {targets['anaerobic'][0]}–{targets['anaerobic'][1]}%"),
])}
<div class="card"><h3>Load mix vs. the {escape(phase_name.lower())} target</h3>
<p class="desc">Bar = share of load in each bucket; the last 7 days show where the mix is heading (few activities, so read them as a direction). Dashed box = target for the current plan phase ({escape(phase_name)}; { "the plan sets no load targets for it, so these are the base phase's" if phase.assumed else "bands in <code>data/plan.json → load_targets</code>"}); over the longer windows it's a reference, not something those months were planned against. The targets are a guide, not a research standard: most load easy and less hard is well supported, the exact percentages are a rule of thumb. Up to {MARGIN["low"]} points outside ({MARGIN["anaerobic"]} for anaerobic) is <b>close</b>: nothing to change, and the grey strip shows how far that goes. Further out is <b>low</b> or <b>high</b>. Only the 28-day mix is judged. Shares are of <i>load</i>, which weighs hard minutes about twice as much as easy ones: 80% of time easy ≈ 65% of load.</p>
<div id="w-lb"></div>{win_panes("lb", lb_win, "28")}</div>
{verdict_box}
{card("c-lwk", "Weekly load by bucket", f"Last 26 weeks, {RUNS_PLUS}, in {'COROS load' if watch else 'TRIMP'} units.")}
<!--coros-load-->
{card("c-lmo", f"Monthly mix since {RECENT_TXT}", f"Share of each month's load. Dashed line = the base-phase floor for low aerobic ({base_low}%). " + by_period(lambda m: f"Low aerobic has been {min(low_by[m]):.0f}–{max(low_by[m]):.0f}% of each {m}'s load since {RECENT_TXT}." if low_by[m] else "No heart-rate load yet.", "span"))}
<div class="card"><h3>Activities, last 8 weeks</h3><p class="desc">{"Our load and bucket split next to what the watch reports." if watch else "Load and bucket split per activity."}</p>
{table(act_cols, rows, num_cols=(2, 4))}
{details(f"Older activities since {RECENT_TXT} ({len(older)})", table(act_cols, older, num_cols=(2, 4)))}</div>
{cmp_html}
"""
    data = {"lwk": weekly, "lmo": monthly, "lcmp": cmp_pts, "lfloor": base_low}
    script = win_toggle("lb", lb_win, "28") + r"""
barChart($('#c-lwk'),{height:230,cats:DATA.lwk.cats,series:DATA.lwk.series,y:{fmt:'int'}});
barChart($('#c-lmo'),{height:230,cats:DATA.lmo.cats,series:DATA.lmo.series,y:{fmt:'int'},pct:true,hlines:[{y:DATA.lfloor}]});
if($('#c-lcmp'))document.querySelector('#c-lcmp').closest('details').addEventListener('toggle',()=>{const c=$('#c-lcmp');if(!c.dataset.done){c.dataset.done=1;
const mx=Math.max(...DATA.lcmp.flatMap(p=>[p.x,p.y]));lineChart(c,{height:260,legend:false,x:{fmt:'int',min:0,max:mx},y:{fmt:'int',min:0,max:mx,title:'our load'},series:[{name:'Same value',color:'var(--ink-3)',points:[{x:0,y:0},{x:mx,y:mx}],width:1,dash:'4 4',noTip:true},{name:'Activity',color:'var(--s1)',points:DATA.lcmp,line:false,dots:true,r:5}]});}});
"""
    return html, data, script



def team_matches():
    """Team sports (config.json → sports.load) with recorded matches and a play_hr: one Load tab each, a match-by-match HR chart
    with the minutes played shaded and a table. (tabs [(sport, label, html)], data, script)."""
    def rec(a):  # seconds the watch was recording (the 10 s HR trace has None in pauses)
        return sum(10 for h in a["hr10"] if h)
    tabs, team_data = [], {}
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
        tabs.append((sp, t["label"], f'<h2>{escape(t["label"])}</h2>\n'
                      + card(f"c-team-{sp}", "Match by match", f"Heart rate from the watch; shaded = on court. A stretch counts as played when the 30-second median HR is {t['play_hr']}+ bpm "
                             f"(on court HR stays high, on the bench it falls within a couple of minutes); bench breaks under {t['play_min_s']} s count as play and play bursts under {t['play_min_s']} s (warm-up) don't. "
                             "HR falls more slowly than it rises, so each shift reads about half a minute long. Gaps in the line = the recording was paused. Hover for the minute; pick a match above the chart.")
                      + f'''\n<div class="card"><h3>Every match</h3><p class="desc">Recorded = time the watch was recording (when it was paused, "of" gives start to end); shifts = stretches on court. COROS load is the watch's own figure.</p>
{table(["Date", "Recorded", "Played", "Shifts", "Avg HR", "COROS load"], rows, num_cols=range(1, 6))}</div>\n'''))
    script = r"""
// one match chart per team sport (DATA.team: {sport: {matches, playHr}}), each with its own match picker
for(const [sp,T] of Object.entries(DATA.team||{})){const box=$('#c-team-'+sp);if(!box||!T.matches.length)continue;
  const draw=i=>{const F=T.matches[i];fresh(box,h=>lineChart(h,{height:260,x:{type:'num',fmt:'int',title:'min'},y:{fmt:'bpm',title:'bpm'},
    bands:F.bands,hlines:[{y:T.playHr,text:'on court ≥ '+T.playHr}],series:[{name:'HR',color:'var(--s6)',points:F.points,width:1.5,gap:0.5}],legend:false,crosshair:true}))};
  toggle(box,T.matches.map((f,i)=>({label:f.label,value:i,on:i===0})),draw);box.previousElementSibling.classList.add('wrap');draw(0)}
"""
    return tabs, {"team": team_data}, script if tabs else ""


def load_page():
    if load_events():
        lb_html, lb_data, lb_script = load_balance()
    else:
        write_load(no_load_doc())
        lb_html, lb_data, lb_script = (no_hr_box() if RUNS else no_runs_box()) + "<!--coros-load-->", {}, ""
    in_html, in_data, in_script = intensity()
    team_tabs, team_data, team_script = team_matches()
    load = [d for d in HEALTH["days"] if d.get("load_short") is not None]
    absorb = 'How well you\'re absorbing it is on <a href="recovery.html">Recovery</a>.' if "recovery" in MODULES else ""
    coros_load = "" if not load else card("c-load", "COROS training load", "The watch's own view: short-term (7-day) vs long-term (42-day) load. COROS only returns the last 30 days, so this chart grows with each refresh.")
    body = f"""
<h1>Training load</h1>
<p class="lede">How hard you're training: the load balance (low aerobic, high aerobic and anaerobic work vs. the plan phase's target, {RUNS_AND.lower()}) and the time spent in each heart-rate zone.
{absorb}</p>
{lb_html.replace('<!--coros-load-->', coros_load)}
{in_html}
"""
    if team_tabs:  # team sports' matches in their own tabs, next to the load they count in
        bar = '<div class="toggle tabs" role="tablist"><button data-tab="load" class="on">Load</button>' + "".join(
            f'<button data-tab="{sp}">{escape(lab)}</button>' for sp, lab, _ in team_tabs) + "</div>"
        head, rest = body.split("</p>", 1)  # the title and intro stay above the tabs
        body = (head + "</p>\n" + bar + '\n<section data-tab="load">' + rest + "</section>\n"
                + "".join(f'<section data-tab="{sp}" hidden>\n{html}</section>\n' for sp, _, html in team_tabs))
    data = {"loadS": [{"x": ms(d["date"]), "y": d["load_short"]} for d in load], "loadL": [{"x": ms(d["date"]), "y": d["load_long"]} for d in load],
            **lb_data, **in_data, **team_data}
    script = r"""
if($('#c-load'))lineChart($('#c-load'),{height:220,x:{type:'time'},y:{fmt:'num',min:0},series:[{name:'Short-term load',color:'var(--s1)',points:DATA.loadS},{name:'Long-term load',color:'var(--s2)',points:DATA.loadL}],crosshair:true});
""" + lb_script + in_script + team_script
    return page("load.html", "Training load", "Load balance vs the plan phase's target, weekly and monthly load, and time per heart-rate zone"
                + (f", and {team_txt(sep=' and ')} match by match." if team_tabs else "."), body, data, script, UPDATED, periods=True)
BUCKET_I = {k: i for i, (k, _, _) in enumerate(BUCKETS)}
BUCKET_NAME = {k: n for k, n, _ in BUCKETS}
