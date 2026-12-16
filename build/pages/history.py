"""history.html: running volume by week / season / year / month, breaks, shoes, analyses, and a tab per other sport (sports.py)."""

import re
from collections import defaultdict
from datetime import date, timedelta
from html import escape

from config import LT1, SHOE_LIMIT_KM, SHOE_WARN_KM
from .no_runs import no_runs_box
from .sports import all_sports_table, sport_tabs
from .common import SPAN_WEEKS, section, SPAN_MONTHS, axis_start, month_label, month_starts, CFG, DIST_U, PERIODS, RECENT, RECENT_D, RECENT_TXT, RUNS, RUNS_DOC, RUN_TYPES, SHOE_RING, SHOE_STYLE, UPDATED, breaks, by_period, card, day, details, dist_txt, km_in_window, ms, page, period_keys, period_of, period_start, table, tiles, weekly_km


# ══ history.html ═════════════════════════════════════════════════════════════

# Each pair's chart colour = the shoe's real colour (agreed 2026-11-29), per Strava gear id: (light, dark, card edge stripes).
# Two-tone shoes: the charts use one colour, the card edge shows the real stripes. Validated with the dataviz palette checker for the
# shoes used in the same seasons (data/shoes.json):
# separation passes in both themes; black and grey fail the chroma band on purpose (they're the real colours), so the table backs them up.
# outline per theme for the pairs whose colour is the card's own (black in dark mode, white in light): (light ring, dark ring)
SHOE_FALLBACK = ["var(--s5)", "var(--s3)", "var(--s1)", "var(--s4)", "var(--s2)", "var(--s6)"]  # a new pair until its real colour is added
NO_SHOE = ("No shoe on Strava", "var(--ink-3)")  # drawn hollow (outline only)


def shoe_css():
    """<style> with --shoe-<id> per theme (as the site's light/dark switch: system preference unless data-theme forces one)."""
    light = "".join(f"--shoe-{i}:{l};" for i, (l, _, _) in SHOE_STYLE.items()) + "".join(f"--ring-{i}:{l};" for i, (l, _) in SHOE_RING.items())
    dark = "".join(f"--shoe-{i}:{d};" for i, (_, d, _) in SHOE_STYLE.items()) + "".join(f"--ring-{i}:{d};" for i, (_, d) in SHOE_RING.items())
    return (f"<style>:root{{{light}}}@media (prefers-color-scheme: dark){{:root:where(:not([data-theme=\"light\"])){{{dark}}}}}"
            f":root[data-theme=\"dark\"]{{{dark}}}</style>")


def shoe_edge(i):
    """CSS background for the card's edge strip: the shoe's real colours as 10 px bands, or its chart colour ('' for an unknown shoe)."""
    cols = (SHOE_STYLE.get(i) or (None, None, None))[2]
    if not cols or len(cols) == 1:
        return f"var(--shoe-{i})" if i in SHOE_STYLE else ""
    return "repeating-linear-gradient(180deg," + ",".join(f"{c} {k * 10}px {(k + 1) * 10}px" for k, c in enumerate(cols)) + ")"


def shoe_list():
    """Shoes from runs.json (the Strava gear snapshot), oldest first: id, short name, model, bought, retired, total km, colour."""
    out = []
    for s in RUNS_DOC.get("shoes", []):
        desc = s.get("description") or ""
        dmy = lambda m: date(int(m[3]), int(m[2]), int(m[1])) if m else None
        iso = lambda x: date.fromisoformat(x[:10]) if x else None
        out.append({"id": s["id"], "name": re.sub(r"\s*\(.*\)$", "", s["name"]), "model": f'{s.get("brand", "")} {s.get("model", "")}'.strip(),
                    # dates: the source's own (intervals.icu has them), else what the athlete wrote in the description (Strava)
                    "bought": iso(s.get("bought")) or dmy(re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", desc)),
                    "retired_on": iso(s.get("retired_on")) or dmy(re.search(r"Retired\D{0,12}(\d{1,2})/(\d{1,2})/(\d{4})", desc, re.I)),
                    "retired": s["retired"], "total": (s.get("total_m") or 0) / 1000})
    out.sort(key=lambda s: s["bought"] or date(1900, 1, 1))
    for i, s in enumerate(out):
        s["color"] = f'var(--shoe-{s["id"]})' if s["id"] in SHOE_STYLE else SHOE_FALLBACK[i % len(SHOE_FALLBACK)]
    return out


def shoes_section(pkeys):
    """History → Shoes: a card per shoe (Strava total vs SHOE_LIMIT_KM), km per shoe per season/year and per month, shoe × run type."""
    shoes = shoe_list()
    if not shoes:
        return "", {}, ""
    sid = {s["id"]: s for s in shoes}
    km = lambda rs: sum((r.get("distance") or 0) for r in rs) / 1000
    runs_of = defaultdict(list)
    for r in RUNS:
        runs_of[r.get("shoe") if r.get("shoe") in sid else None].append(r)
    cards = []
    # active ones first, those past the limit leading; then newest first
    for s in sorted(shoes, key=lambda s: (s["retired"], s["total"] < SHOE_LIMIT_KM, -(s["bought"] or date(1900, 1, 1)).toordinal())):
        rs = runs_of[s["id"]]
        tot = s["total"]
        lvl = "" if s["retired"] else "bad" if tot >= SHOE_LIMIT_KM else "warn" if tot >= SHOE_WARN_KM else "good"
        alert = ("" if s["retired"] else
                 f'<div class="alert bad">Past {dist_txt(SHOE_LIMIT_KM)}: time to replace</div>' if tot >= SHOE_LIMIT_KM else
                 f'<div class="alert warn">{dist_txt(SHOE_LIMIT_KM - tot, ".0f")} to {SHOE_LIMIT_KM}: start looking for a replacement</div>' if tot >= SHOE_WARN_KM else "")
        types = defaultdict(float)
        for r in rs:
            types[r["type"]] += (r.get("distance") or 0) / 1000
        run_km = km(rs)
        mix = " · ".join(f"{lab.lower()} {types[t] / run_km:.0%}" for t, lab, _ in sorted(RUN_TYPES, key=lambda x: -types[x[0]])
                         if run_km and types[t] / run_km >= 0.1)
        other = tot - run_km
        bought = s["bought"].strftime("%-d %b %Y") if s["bought"] else "?"
        # retired: Strava only has a flag, so the date is the last run in them
        ret_on = s["retired_on"] or (day(rs[-1]) if s["retired"] and rs else None)  # Strava has only a flag: the description's date, else the last run
        span = ""
        if s["retired"] and ret_on and s["bought"]:
            # to the nearest half year, as the athlete writes it in the descriptions ("2 years", "2.5 years"); months under a year
            yrs = round((ret_on - s["bought"]).days / 365.25 * 2) / 2
            months = round((ret_on - s["bought"]).days / 30.44)
            span = f" ({yrs:g} year{'s' if yrs != 1 else ''})" if yrs >= 1 else f" ({months} months)"
        # four lines: bought / retired or last run / runs and km / mix by type of run
        if s["retired"]:
            when = f'Retired {ret_on.strftime("%-d %b %Y")}{span}' if ret_on else "Retired"
        else:
            when = f'Last run {day(rs[-1]).strftime("%-d %b %Y")}' if rs else "No runs yet"
        ft = [f"Bought {bought}", when,
              (f'{len(rs)} runs · {dist_txt(run_km, ".0f")}' + (f' · +{dist_txt(other, ".0f")} hiking' if other >= 5 else "")) if rs else "", mix]
        cards.append(f'<div class="shoe{" retired" if s["retired"] else ""}" style="--c:{s["color"]};--edge:{shoe_edge(s["id"]) or s["color"]}{f';--ring:var(--ring-{s["id"]})' if s["id"] in SHOE_RING else ''}"><div class="nm">{escape(s["name"])}</div>'
                     f'<div class="md">{escape(s["model"])}</div><div class="km">{dist_txt(tot, ".0f")} <small>of {dist_txt(SHOE_LIMIT_KM, ".0f", False)}</small></div>'
                     f'<div class="bar"><i class="{lvl}" style="width:{min(tot / SHOE_LIMIT_KM, 1) * 100:.0f}%"></i></div>'
                     f'<div class="ft">{"<br>".join(x for x in ft if x)}</div>{alert}</div>')
    series_def = [(s["name"], s["color"], s["id"]) for s in shoes] + [(NO_SHOE[0], NO_SHOE[1], None)]
    extra = lambda i: {"ring": f"var(--ring-{i})"} if i in SHOE_RING else {} if i else {"hollow": True}
    # per season / year
    per = {}
    for mode, _ in PERIODS:
        b = defaultdict(lambda: defaultdict(float))
        for r in RUNS:
            b[r.get("shoe") if r.get("shoe") in sid else None][period_of(day(r), mode)] += (r.get("distance") or 0) / 1000
        per[mode] = [{"name": n, "color": c, "values": [round(b[i][k]) for k in pkeys[mode]], **extra(i)}
                     for n, c, i in series_def if any(b[i].values())]
    # per month since recent_from (as the rest of the site's "recent" views)
    end = date.fromisoformat(UPDATED)
    months = month_starts(axis_start(RECENT_D.replace(day=1), day(RUNS[0]), end, months=SPAN_MONTHS), end)
    mb = defaultdict(lambda: defaultdict(float))
    for r in RUNS:
        if r["start_local"] >= RECENT:
            mb[r.get("shoe") if r.get("shoe") in sid else None][r["start_local"][:7]] += (r.get("distance") or 0) / 1000
    monthly = {"cats": [{"key": m.strftime("%Y-%m"), "label": month_label(m, months), "title": m.strftime("%B %Y")} for m in months],
               "series": [{"name": n, "color": c, "values": [round(mb[i][m.strftime("%Y-%m")], 1) for m in months], **extra(i)}
                          for n, c, i in series_def if any(mb[i].values())]}
    # shoe × run type (km)
    rows = []
    for n, c, i in series_def:
        rs = runs_of[i]
        if not rs:
            continue
        t_km = {t: sum((r.get("distance") or 0) for r in rs if r["type"] == t) / 1000 for t, _, _ in RUN_TYPES}
        rows.append([f'<span class="legend"><span><i class="sq" style="background:{c}"></i>{escape(n)}</span></span>', str(len(rs)), dist_txt(km(rs), ".0f", False)]
                    + [dist_txt(t_km[t], ".0f", False) if t_km[t] >= 0.5 else "" for t, _, _ in RUN_TYPES])
    nos = runs_of[None]
    no_desc = (f"{len(nos)} runs ({dist_txt(km(nos), ".0f")}, {nos[0]['start_local'][:4]}–{nos[-1]['start_local'][:4]}) have no shoe: they're from before the first shoe on Strava "
               + (f"(bought {shoes[0]['bought'].strftime('%-d %b %Y')})" if shoes[0]["bought"] else "") + ": the dashed outline."
               if nos else "Every run has a shoe.")
    html = f"""
<h2 id="shoes">Shoes</h2>{shoe_css()}
<div class="card"><h3>Every pair</h3><p class="desc">Distance is Strava's total for each shoe (it includes hikes); the bar fills at {dist_txt(SHOE_LIMIT_KM)}, the usual point to replace a running shoe
(amber from {dist_txt(SHOE_WARN_KM)}, red past {dist_txt(SHOE_LIMIT_KM, ".0f", False)}; retired shoes greyed, with the retired date from the shoe's Strava description, else its last run). Each pair's colour is the shoe's own (the edge shows two-tone shoes' stripes).
Runs, run {DIST_U} and the mix by type of run count only runs.</p>
<div class="grid shoes">{"".join(cards)}</div></div>
{card("c-shoes-per", "Distance by shoe, per season or year", f"Hover a segment for {DIST_U}. " + no_desc) if not one_period(pkeys) else ""}
{card("c-shoes-month", f"Distance by shoe, per month (since {RECENT_TXT if months[0] == RECENT_D.replace(day=1) else months[0].strftime('%B %Y')})", "Which shoe carried each month: shows the rotation and when a new pair takes over.",
      details(f"Table: {DIST_U} by shoe and type of run", table(["Shoe", "Runs", DIST_U] + [lab for _, lab, _ in RUN_TYPES], rows, num_cols=tuple(range(1, 3 + len(RUN_TYPES))))))}
"""
    data = {"shoesPer": per, "shoesMonth": monthly}
    script = """
if($('#c-shoes-per'))onPeriod(p=>fresh($('#c-shoes-per'),h=>barChart(h,{height:240,cats:DATA.cats[p],series:DATA.shoesPer[p],y:{fmt:'km'},ml:54,total:true})));
barChart($('#c-shoes-month'),{height:220,cats:DATA.shoesMonth.cats,series:DATA.shoesMonth.series,y:{fmt:'km'},ml:54,total:true});
"""
    return html, data, script


def one_period(pkeys):
    """A single season and a single year so far: a chart per period would be one bar, its table says the same."""
    return all(len(pkeys[m]) <= 1 for m, _ in PERIODS)


def tab_bar(tabs):
    """The .tabs toggle for TAB_JS (template.py); a single tab needs none."""
    if len(tabs) < 2:
        return ""
    on = ' class="on"'
    return ('<div class="toggle tabs" role="tablist">'
            + "".join(f'<button data-tab="{k}"{on if i == 0 else ""}>{n}</button>' for i, (k, n) in enumerate(tabs)) + "</div>")


def analyses_section():
    """History → Analyses: config.json → analyses, the athlete's one-off analysis pages (usually frozen copies), newest first."""
    items = sorted(CFG.get("analyses", []), key=lambda a: a.get("date", ""), reverse=True)
    if not items:
        return ""
    def tile(a):
        when = date.fromisoformat(a["date"]).strftime("%-d %b %Y") if a.get("date") else ""
        foot = " · ".join(x for x in (when, escape(a.get("summary", ""))) if x)
        return f'<a class="tile" href="{escape(a["href"])}"><div class="value sm">{escape(a["title"])} →</div><div class="foot">{foot}</div></a>'
    return (f'<h2 id="analyses">Analyses</h2><p class="desc">One-off analyses, newest first. Each is a snapshot as of its date: '
            f'its numbers are not refreshed, the other pages are.</p><div class="grid links">{"".join(tile(a) for a in items)}</div>')


TITLE, WHAT = "Training history", "Running volume by week, season or year and month, breaks, shoes, one-off analyses, and the other sports."


def sports_lede(tabs):
    """The lede's sentence on the sport tabs, e.g. "Football, climbing and the other sports have a tab each."  """
    names = [n for k, n, _ in tabs if k != "other-sports"] + (["the other sports"] if any(k == "other-sports" for k, _, _ in tabs) else [])
    if not names:
        return ""
    said = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f" {said[:1].upper() + said[1:].lower()} {'has its own tab' if len(names) == 1 else 'have a tab each'}."


def history():
    if not RUNS:  # no runs yet: the box, then the other sports if there are any
        an = analyses_section()
        s_tabs, s_data, s_script = sport_tabs()
        both = all_sports_table()
        tabs = tab_bar([("volume", "Running"), *([("analyses", "Analyses")] if an else []), *((k, n) for k, n, _ in s_tabs)])
        body = (f'<h1>{TITLE}</h1><p class="lede">Volume by week, season or year and month, the breaks in between, and the shoes.{sports_lede(s_tabs)}</p>'
                + tabs + f'<section data-tab="volume">{no_runs_box()}{both}</section>'
                + (f'<section data-tab="analyses" hidden>{an}</section>' if an else "")
                + "".join(f'<section data-tab="{k}" hidden>\n{h}</section>\n' for k, _, h in s_tabs))
        return page("history.html", TITLE, WHAT, body, s_data, s_script, UPDATED, sources=False, periods=bool(s_tabs))
    end = date.fromisoformat(UPDATED)
    wk = weekly_km()
    # calendar rows: one per season or year; a week goes to the period its Monday falls in
    weeks = {mode: [{"y": period_of(m, mode), "w": min((m - period_start(period_of(m, mode), mode)).days // 7, 52),
                     "km": round(v[0], 1), "runs": v[1], "start": ms(m.isoformat())} for m, v in sorted(wk.items())] for mode, _ in PERIODS}
    years = sorted({day(r).year for r in RUNS})
    pkeys = {mode: period_keys(mode, date(1900, 1, 1)) for mode, _ in PERIODS}
    types = RUN_TYPES
    longs = [r for r in RUNS if r["type"] == "long" and r["start_local"] >= RECENT and r.get("easy_share") is not None]
    long_easy = sum(1 for r in longs if r["easy_share"] >= 0.8)
    type_def = {
        "easy": f"No structure, and at least 80% of the time at or below {LT1} bpm (LT1), as the plan defines easy. Strides (+ 90 s of HR lag) are left out. Runs without HR count here.",
        "steady": f"Easy by name or structure, but more than 20% of the time above {LT1} bpm: steady or moderately hard running.",
        "long": f"75 min or more (or named long and 60 min or more), whatever the intensity. {long_easy} of {len(longs)} long runs since {RECENT_TXT} stayed at least 80% below {LT1} bpm.",
        "tempo": "A sustained hard block (tempo, threshold, progressive, “speedy”), usually with warm-up and cool-down.",
        "intervals": "Repeated fast reps with recoveries: repeats, sprints, series, hill repeats, over-unders.",
        "race": "Named “&lt;dist&gt;K …” or tagged Race on Strava.",
    }
    type_rows = [[f'<span class="legend"><span><i class="sq" style="background:{col}"></i>{lab}</span></span>', type_def[t]] for t, lab, col in RUN_TYPES]
    type_table = table(["Type", "What it means"], type_rows)
    by_key = {mode: defaultdict(list) for mode, _ in PERIODS}
    for r in RUNS:
        for mode, _ in PERIODS:
            by_key[mode][period_of(day(r), mode)].append(r)
    per_type = {mode: [{"name": lab, "color": col, "values": [round(sum((r.get("distance") or 0) for r in by_key[mode][k] if r["type"] == t) / 1000) for k in pkeys[mode]]}
                       for t, lab, col in types] for mode, _ in PERIODS}
    totals = {}
    for mode, _ in PERIODS:
        totals[mode] = []
        for k in pkeys[mode]:
            rs = by_key[mode][k]
            km = sum((r.get("distance") or 0) for r in rs) / 1000
            hours = sum((r.get("moving_time") or 0) for r in rs) / 3600
            longest = max(((r.get("distance") or 0) / 1000 for r in rs), default=0)
            active_weeks = len({day(r).isocalendar()[:2] for r in rs})
            totals[mode].append([k, str(len(rs)), dist_txt(km, ".0f", False), f"{hours:.0f}", dist_txt(km / max(active_weeks, 1), ".0f", False), dist_txt(longest, ".1f", False)])

    # monthly km for line
    mk = defaultdict(float)
    for r in RUNS:
        mk[r["start_local"][:7]] += (r.get("distance") or 0) / 1000
    mseries = [{"x": ms(m.isoformat()), "y": round(mk.get(m.strftime("%Y-%m"), 0), 1), "title": m.strftime("%B %Y")}
               for m in month_starts(axis_start(None, day(RUNS[0]), end, months=SPAN_MONTHS), end)]

    brk_rows = []
    for a, b, n in breaks(21):  # newest first after reverse(); rows before recent_from go in a collapsible
        before = km_in_window(a + timedelta(days=1), 4)[1] / 4
        after = km_in_window(b + timedelta(weeks=4), 4)[1] / 4
        brk_rows.append([a.isoformat(), b.isoformat(), str(n), dist_txt(before, ".0f", False), dist_txt(after, ".0f", False)])
    brk_rows.reverse()
    old_brk = [r for r in brk_rows if r[1] < RECENT]
    brk_cols = ["Last run", "Back on", "Days off", f"{DIST_U}/wk before", f"{DIST_U}/wk after"]

    new_brk = [r for r in brk_rows if r[1] >= RECENT]
    if brk_rows:
        brk_html = f"""<h2>Breaks</h2>
<div class="card"><h3>Breaks of 3+ weeks</h3><p class="desc">Average weekly {DIST_U} in the 4 weeks before the break and the 4 weeks after returning.{f" Since {RECENT_TXT}; older breaks below." if old_brk and new_brk else ""}</p>
{table(brk_cols, new_brk, num_cols=(2, 3, 4)) if new_brk else f'<p class="small">None since {RECENT_TXT}.</p>'}
{details(f"Breaks before {RECENT_TXT} ({len(old_brk)})", table(brk_cols, old_brk, num_cols=(2, 3, 4))) if old_brk else ""}</div>"""
    elif (end - day(RUNS[0])).days >= 8 * 7:  # a few weeks of runs can't have had one: nothing to say yet
        brk_html = f'<h2>Breaks</h2><p class="sub">No break of 3+ weeks since your first run ({day(RUNS[0]).strftime("%-d %b %Y")}).</p>'
    else:
        brk_html = ""
    totals_html = by_period(lambda m: table([m.capitalize(), "Runs", DIST_U, "Hours", f"{DIST_U} per active week", f"Longest ({DIST_U})"], totals[m], num_cols=(1, 2, 3, 4, 5)))
    tot_km = sum((r.get("distance") or 0) for r in RUNS) / 1000
    longest_run = max(RUNS, key=lambda r: r.get("distance") or 0)
    def so_far(mode):
        """km in the current season/year vs the previous one up to the same day."""
        k = period_of(end, mode)
        s0 = period_start(k, mode)
        p0 = period_start(period_of(s0 - timedelta(days=1), mode), mode)
        cut = p0 + (end - s0)
        now = sum((r.get("distance") or 0) for r in RUNS if s0 <= day(r) <= end) / 1000
        prev = sum((r.get("distance") or 0) for r in RUNS if p0 <= day(r) <= cut) / 1000
        return k, now, period_of(p0, mode), prev
    data = {"weeks": weeks, "cats": {mode: [{"key": k, "label": k} for k in pkeys[mode]] for mode, _ in PERIODS}, "perType": per_type,
            "monthly": mseries, "gaps": [{"x0": ms(a.isoformat()), "x1": ms(b.isoformat())} for a, b, _ in breaks(56)]}
    shoe_html, shoe_data, shoe_script = shoes_section(pkeys)
    data.update(shoe_data)
    an_html = analyses_section()
    s_tabs, s_data, s_script = sport_tabs()
    data.update(s_data)
    tabs = tab_bar([("volume", "Volume"), *([("shoes", "Shoes")] if shoe_html else []), *([("analyses", "Analyses")] if an_html else []),
                    *((k, n) for k, n, _ in s_tabs)])
    body = f"""
<h1>{TITLE}</h1>
<p class="lede">Every run since {RUNS[0]['start_local'][:10]}: volume by week, season or year and month, the breaks in between{", the shoes" if shoe_html else ""}{", and the one-off analyses" if an_html else ""}.
Races, PRs and build-ups are on <a href="races.html">Races</a>.{sports_lede(s_tabs)}</p>
{tiles([
    ("Runs", str(len(RUNS)), f"{years[0]}–{years[-1]}"),
    ("Distance", f"{dist_txt(tot_km, ",.0f")}", f"{sum((r.get('moving_time') or 0) for r in RUNS) / 3600:,.0f} h moving"),
    (by_period(lambda m: f"{so_far(m)[0]} so far", "span"), by_period(lambda m: f"{dist_txt(so_far(m)[1], ".0f")}", "span"),
     by_period(lambda m: f"{so_far(m)[2]} to the same date: {dist_txt(so_far(m)[3], ".0f")}", "span")),
    ("Longest run", f"{dist_txt((longest_run.get('distance') or 0) / 1000, ".1f")}", longest_run["start_local"][:10]),
])}
{tabs}
<section data-tab="volume">
<h2>Volume</h2>
{section("history.html", card("c-cal", "Weekly distance", "Each square is a week (Monday start); one row per " + by_period(lambda m: "season, starting in September" if m == "season" else "calendar year", "span") + f". Darker = more {DIST_U}."),
          (end - day(RUNS[0])).days >= 7 * SPAN_WEEKS, "Weekly distance", f"once your runs span {SPAN_WEEKS} weeks (the last weeks are on the overview until then)")}
{card("c-years", "Distance by type of run, per season or year", f"Type from the run name plus a few hand overrides; easy vs steady from heart rate. Seasons run 1 Sep → 31 Aug; switch to calendar years at the top. Hover a segment for {DIST_U}.",
      type_table + details("Table: totals", totals_html)) if not one_period(pkeys) else
 f"""<div class="card"><h3>Distance by type of run</h3><p class="desc">Type from the run name plus a few hand overrides; easy vs steady from heart rate. A chart per season or year starts with your second one.</p>
{table(["Type", "What it means", "Runs", DIST_U], [row + [str(sum(1 for r in RUNS if r["type"] == t)), dist_txt(sum((r.get("distance") or 0) for r in RUNS if r["type"] == t) / 1000, ".0f", False)]
                                                for row, (t, _, _) in zip(type_rows, RUN_TYPES) if any(r["type"] == t for r in RUNS)], num_cols=(2, 3))}
{totals_html}</div>"""}
{section("history.html", card("c-monthly", "Monthly distance", "Shaded = breaks of 8+ weeks without running."), (end.year - day(RUNS[0]).year) * 12 + end.month - day(RUNS[0]).month + 1 >= SPAN_MONTHS,
          "Monthly distance", f"once your runs span {SPAN_MONTHS} calendar months")}
{brk_html}
{all_sports_table()}
</section>
{f'<section data-tab="shoes" hidden>{shoe_html}</section>' if shoe_html else ""}
{f'<section data-tab="analyses" hidden>{an_html}</section>' if an_html else ""}
{"".join(f'<section data-tab="{k}" hidden>{chr(10)}{h}</section>{chr(10)}' for k, _, h in s_tabs)}"""
    script = r"""
onPeriod(p=>{fresh($('#c-cal'),h=>calendar(h,{weeks:DATA.weeks[p],thresholds:[1,10,20,30,40],lab:p==='season'?52:36}));
  if($('#c-years'))fresh($('#c-years'),h=>barChart(h,{height:260,cats:DATA.cats[p],series:DATA.perType[p],y:{fmt:'km'},ml:54,total:true}))});
lineChart($('#c-monthly'),{height:240,x:{type:'time'},y:{fmt:'km',min:0},bands:DATA.gaps,series:[{name:'km',color:'var(--s1)',points:DATA.monthly}],crosshair:true,ml:54});
""" + shoe_script + s_script
    return page("history.html", TITLE, WHAT, body, data, script, UPDATED, periods=True)
