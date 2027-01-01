"""recovery.html: HRV, resting HR, sleep and how they relate to runs."""

import statistics as st
from datetime import date, timedelta
from html import escape


from .common import section, shown, HEALTH, HEALTH_SRC, HRV_MIN_NIGHTS, HRV_WINDOW, RUNS, RUNS_DOC, UPDATED, card, ms, pace, page, run_link, run_sub, slot, table, tiles


# ══ recovery.html ════════════════════════════════════════════════════════════

def recovery():
    days = HEALTH["days"]
    if not days:  # the module is on but nothing was pulled yet (a first build)
        body = ("<h1>Recovery</h1><p class=\"lede\">No daily health data yet: HRV, resting HR and sleep appear here after the "
                f"first pull from {escape(HEALTH_SRC)} (docs/integrations.md).</p>")
        return page("recovery.html", "Recovery", "HRV, resting HR and sleep.", body, {}, "", UPDATED)
    start = days[0]["date"]
    hrv = [{"x": ms(d["date"]), "y": d["hrv"], "title": d["date"],
            "extra": [{"value": f"{d['hrv_lo']}–{d['hrv_hi']} ms", "label": "normal range"}] if d.get("hrv_lo") is not None else []}
           for d in days if d.get("hrv")]
    hrv_range = [{"x": ms(d["date"]), "lo": d["hrv_lo"], "hi": d["hrv_hi"]} for d in days if d.get("hrv_lo")]
    hrv_base = [{"x": ms(d["date"]), "y": d["hrv_base"]} for d in days if d.get("hrv_base")]
    rhr = [{"x": ms(d["date"]), "y": d["rhr"]} for d in days if d.get("rhr")]
    rhr7 = []
    for i, d in enumerate(days):
        win = [x["rhr"] for x in days[max(0, i - 6):i + 1] if x.get("rhr")]
        if d.get("rhr") and len(win) >= 4:
            rhr7.append({"x": ms(d["date"]), "y": round(st.mean(win), 1)})
    sleep_days = [d for d in days if d.get("sleep_min")]
    sleep = {"cats": [{"key": d["date"], "label": date.fromisoformat(d["date"]).strftime("%-d %b") if date.fromisoformat(d["date"]).day == 1 else "",
                       "title": date.fromisoformat(d["date"]).strftime("%a %-d %b") + (f" · score {d['sleep_score']}" if d.get("sleep_score") else ""),
                       # COROS's total: the stages plus the minutes awake, as on the watch
                       "total": round(d["sleep_min"] / 60, 3), "totalLabel": "total" + (f" (incl. {d['awake_min']}' awake)" if d.get("awake_min") else "")}
                      for d in sleep_days],
             "series": [{"name": "Deep", "color": "var(--z5)", "values": [round(d.get("deep_min", 0) / 60, 2) for d in sleep_days]},
                        {"name": "Light", "color": "var(--z2)", "values": [round(d.get("light_min", 0) / 60, 2) for d in sleep_days]},
                        {"name": "REM", "color": "var(--s3)", "values": [round(d.get("rem_min", 0) / 60, 2) for d in sleep_days]}]}
    stages = any(d.get("deep_min") or d.get("light_min") or d.get("rem_min") for d in sleep_days)
    if not stages:  # a source with total sleep only (e.g. intervals.icu): one bar per night
        sleep["series"] = [{"name": "Sleep", "color": "var(--s1)", "values": [round(d["sleep_min"] / 60, 2) for d in sleep_days]}]
    load = [d for d in days if d.get("load_short") is not None]

    # readiness vs runs
    by_date = {d["date"]: d for d in days}
    # the "usual" HR for a speed: steady runs from 1 Jan of the year before the health data starts
    ref_y = int(start[:4]) - 1
    fit_runs = [r for r in RUNS if r.get("steady_n", 0) >= 12 and r["type"] != "race" and r["start_local"] >= f"{ref_y}-01-01"]
    fit_runs = fit_runs or [r for r in RUNS if r.get("steady_n", 0) >= 12 and r["type"] != "race"]
    slope = RUNS_DOC["hr_speed_slope"]
    has_usual = bool(fit_runs and slope)  # else there's no "usual" to compare with: HRV, resting HR and sleep stand alone
    if has_usual:
        mv, mh = st.mean(r["steady_v"] for r in fit_runs), st.mean(r["steady_hr"] for r in fit_runs)
    rows, pts = [], []
    for r in RUNS:
        dstr = r["start_local"][:10]
        if dstr < start or dstr not in by_date:
            continue
        d = by_date[dstr]
        prior = [by_date[k]["rhr"] for k in by_date if dstr > k >= (date.fromisoformat(dstr) - timedelta(days=14)).isoformat() and by_date[k].get("rhr")]
        rhr_delta = d["rhr"] - st.median(prior) if d.get("rhr") and len(prior) >= 5 else None
        hrv_delta = d["hrv"] - d["hrv_base"] if d.get("hrv") and d.get("hrv_base") else None
        status = None
        if d.get("hrv") and d.get("hrv_lo"):
            status = "bad" if d["hrv"] < d["hrv_lo"] else "good" if d["hrv"] > d["hrv_hi"] else "warn"
        resid = round(r["steady_hr"] - (mh + slope * (r["steady_v"] - mv)), 1) if has_usual and r.get("steady_n", 0) >= 8 else None
        label = {"bad": "below normal", "good": "above normal", "warn": "normal"}.get(status, "–")
        rows.append([dstr, run_link(r["id"], r["name"]), f'<span class="st {status or ""}">{d.get("hrv", "–")} ms · {label}</span>',
                     f"{rhr_delta:+.0f}" if rhr_delta is not None else "–", f"{d['sleep_min'] / 60:.1f}" if d.get("sleep_min") else "–",
                     pace(1000 / (r["distance"] / r["moving_time"])) if r.get("distance") and r.get("moving_time") else "–",
                     str(r.get("hr_med") or "–"), f"{resid:+.0f}" if resid is not None else "–"])
        if resid is not None and hrv_delta is not None:
            pts.append({"x": hrv_delta, "y": resid, "title": r["name"], "sub": run_sub(r), "label": "HR residual (bpm)",
                        "extra": [{"value": f"{d['hrv']} ms", "label": f"HRV (baseline {d['hrv_base']})"}]})
    rows.reverse()
    cols = ["Date", "Run", "HRV that morning", "RHR vs 14 d", "Sleep (h)", "Pace", "Median HR", "HR residual"]
    if has_usual:
        residual_txt = (", the night's sleep, and an <b>HR residual</b>: how much higher (+) or lower (−) your HR was on steady segments\n"
                        f"than your {ref_y}–{(ref_y + 1) % 100:02d} average for that speed. Positive = the run cost more than usual.")
        ready_card = card("c-ready", "HR residual vs HRV that morning", f"x: HRV minus baseline (ms). y: HR residual (bpm). {len(pts)} runs so far, too few for conclusions; the pattern to look for is a cloud sloping down to the right.")
    else:
        cols, rows = cols[:-1], [x[:-1] for x in rows]
        residual_txt = " and the night's sleep. How much a run cost compared with your usual needs more runs with heart rate."
        ready_card = ""

    last = days[-1]
    last_hrv = next((d for d in reversed(days) if d.get("hrv")), {"hrv": "–", "date": "no HRV yet"})
    rhr_recent = [d["rhr"] for d in days[-7:] if d.get("rhr")]
    rhr_prev = [d["rhr"] for d in days[-37:-7] if d.get("rhr")]
    sleep_recent = [d["sleep_min"] for d in days[-7:] if d.get("sleep_min")]
    last_load = load[-1] if load else {}
    base_peak = max((d for d in days if d.get("hrv_base")), key=lambda d: d["hrv_base"], default=None)
    base_first = base_peak["hrv_base"] if base_peak else None
    base_last = next((d["hrv_base"] for d in reversed(days) if d.get("hrv_base")), None)

    data = {"hrv": hrv, "hrvRange": hrv_range, "hrvBase": hrv_base, "rhr": rhr, "rhr7": rhr7, "sleep": sleep,
            "ready": pts}
    computed = any(d.get("hrv_range") == "computed" for d in days)
    hrv_desc = ("COROS's nightly average (dated by wake-up day). Shaded band = COROS's normal range; the thin line is the rolling baseline."
                if HEALTH_SRC == "COROS" and not computed else
                f"Nightly HRV as {escape(HEALTH_SRC)} reports it (dated by wake-up day). Thin line = your baseline (mean of the last "
                f"{HRV_WINDOW} nights); shaded band = your normal range (baseline ± 1 standard deviation of those nights), "
                "computed from your own data: HRV from different devices can't be compared, only against yourself.")
    body = f"""
<h1>Recovery</h1>
<p class="lede">How you're absorbing the training: nightly HRV, resting HR and sleep from {HEALTH_SRC} since {start}, and how they line up with how runs went.
{'What the training is made of is on <a href="load.html">Load</a>.' if shown("load.html") else ""}
This page is meant to grow: the relationship between readiness and run quality only becomes reliable with months of data.</p>
<h2>Readiness</h2>
{tiles([
    ("Last night's HRV", f"{last_hrv['hrv']} ms", f"{last_hrv['date']}" + (f" · normal {last_hrv['hrv_lo']}–{last_hrv['hrv_hi']}" if last_hrv.get("hrv_lo") is not None else "")),
    ("HRV baseline", f"{base_last} ms" if base_last else "–", f"peak {base_first} ms on {base_peak['date']}" if base_peak else f"after {HRV_MIN_NIGHTS} nights"),
    ("Resting HR, 7 days", f"{st.mean(rhr_recent):.0f} bpm" if rhr_recent else "–", f"previous 30 days {st.mean(rhr_prev):.0f} bpm" if rhr_prev else ""),
    ("Sleep, 7 days", f"{st.mean(sleep_recent) / 60:.1f} h" if sleep_recent else "–", "average per night"),
] + ([("Training load ratio", f"{last_load['load_short'] / last_load['load_long']:.2f}" if last_load.get("load_long") else "–",
       f"short {last_load.get('load_short', '–')} / long {last_load.get('load_long', '–')} ({last_load.get('date', '')})")] if last_load else []))}
<h2>Heart-rate variability</h2>
{card("c-hrv", "Nightly HRV", hrv_desc)}
{slot("recovery.html", "hrv")}
<h2>Resting heart rate</h2>
{card("c-rhr", "Resting HR", "Daily value and 7-day average. A jump of 5+ bpm over your average usually means illness, poor sleep, heat or accumulated fatigue.")}
<h2>Sleep</h2>
{card("c-sleep", "Sleep per night by stage", "Hours of deep, light and REM sleep, dated by wake-up day.") if stages else
  card("c-sleep", "Sleep per night", f"Hours asleep, dated by wake-up day ({escape(HEALTH_SRC)} gives no sleep stages).")}
{slot("recovery.html", "after-sleep")}
{section("recovery.html", f"""<h2>Readiness vs. how runs went</h2>
<p class="sub">For each run since {start}: that morning's HRV and resting HR{residual_txt}</p>
{ready_card}
<div class="card">{table(cols, rows, num_cols=range(3, len(cols)))}</div>
""", rows, "Readiness vs. how runs went", "with your first runs")}{'<p class="small">The observations log (illness, pain, HRV dips, tests) is on <a href="reviews.html#observations">Reviews</a>, in its own section after the training reviews.</p>' if shown("reviews.html") else ""}
"""
    script = r"""
lineChart($('#c-hrv'),{height:260,x:{type:'time'},y:{fmt:'ms',title:'ms'},ranges:[{color:'var(--s1)',points:DATA.hrvRange}],
  series:[{name:'Nightly HRV',color:'var(--s1)',points:DATA.hrv,dots:true,r:3,width:1.5},{name:'Baseline',color:'var(--ink-3)',points:DATA.hrvBase,width:1.5,noTip:true}],crosshair:true});
lineChart($('#c-rhr'),{height:240,x:{type:'time'},y:{fmt:'bpm',title:'bpm'},
  series:[{name:'Resting HR',color:'var(--s2)',points:DATA.rhr,width:1.5,opacity:.55},{name:'7-day average',color:'var(--s2)',points:DATA.rhr7}],crosshair:true});
barChart($('#c-sleep'),{height:240,cats:DATA.sleep.cats,series:DATA.sleep.series,y:{fmt:'h'},tipFmt:'hm'});
if($('#c-ready'))lineChart($('#c-ready'),{height:260,x:{fmt:'int'},y:{fmt:'int',title:'bpm vs usual'},series:[{name:'Run',color:'var(--s1)',points:DATA.ready,line:false,dots:true,r:5}],
  hlines:[{y:0,text:''}]});
"""
    return page("recovery.html", "Recovery", f"{HEALTH_SRC} HRV, resting HR and sleep, and how they relate to how runs went.", body, data, script, UPDATED)
