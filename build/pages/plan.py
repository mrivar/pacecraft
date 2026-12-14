"""plan.html: the training plan week by week, templates, paces, leg programme, rules."""

import re
import statistics as st
from collections import defaultdict
from datetime import date, timedelta
from html import escape
from pathlib import Path

from config import EASY_SHARE, LT1
from config import REF_HR
from phases import COLOURS
from .common import GYM_APP, RUNS_PLUS, DAYS, DAY_NAMES, DIST_U, TEAM, team_txt, HEALTH, LB_PER_KG, LEG_ROUTINES, OTHER, PHASES, PLAN, RACES_DOC, REVIEWS, RUNS, STRENGTH, TODAY, UPDATED, box, card, day, dist_txt, fdate, ms, page, score_badge, slot, table, v150_txt, v150_weekly, weekly_km, wt_txt
from .load import load_events, mix_bars
from .strength import routine_html
from .weeks import SPIKE_DAYS, SPIKE_OVER, RUN_SESSIONS, day_done, planned_spikes, spike_pct, spike_txt, week_days
from .reviews import review_score


class _Labels(dict):
    def __missing__(self, key):  # a session type not configured (e.g. a team sport no longer in sports.load): its name
        return key.capitalize()


TYPE_LABEL = _Labels({"easy": "Easy", "long": "Long", "quality": "Quality", "race": "Race", "legs": "Legs", "rest": "Rest",
                      **{n: t["label"] for n, t in TEAM.items()}})  # team sports (config.json → sports.load) are session types too


def chip(sess):
    link = ' <a class="small" href="plan.html#leg-rx">RIR table →</a>' if sess.get("rx") else ""
    return f'<span class="chip {sess["t"]}{" team" if sess["t"] in TEAM else ""}"><b>{TYPE_LABEL[sess["t"]]}</b>{escape(sess["txt"])}{link}</span>'


WEEK_LABELS = {"peak": "peak", "taper": "taper", "recovery": "recovery"}  # plan.json → weeks[].label, shown as a pill


def week_note(w):
    """A plan week's note (only what the week's grid can't show), with a link to the review behind it (plan.json → note_review).
    The note is plain text, or a list of labelled points [{k, v}] (v a string or a list of sub-points; **bold** allowed)."""
    rv = w.get("note_review")
    link = f' <a href="reviews.html#r-{rv}">Review {date.fromisoformat(rv).strftime("%-d %b")} →</a>' if rv else ""
    n = w["note"]
    if isinstance(n, str):
        return escape(n) + link
    md = lambda x: re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(x))
    body = lambda v: md(v) if isinstance(v, str) else "<ul>" + "".join(f"<li>{md(x)}</li>" for x in v) + "</ul>"
    items = "".join(f'<li><b>{escape(p["k"])}</b>{" · " if isinstance(p["v"], str) else ""}{body(p["v"])}</li>' for p in n)
    return f'<ul class="wnote">{items}</ul>' + (f'<span class="wnote-rv">{link.strip()}</span>' if link else "")


def race_link(dd):
    """'Race plan →' link for a goal race on this day that has a race-day plan (races.json → goals[].plan)."""
    return next((f'<a class="small" href="races.html#race-{g["date"]}">Race plan →</a>' for g in RACES_DOC["goals"]
                 if g["date"] == dd.isoformat() and g.get("plan")), "")


def team_open(w, sport, dd, today):
    """Can this day still take this team sport instead of its run? Only on the sport's days (config.json → sports.load →
    days), in a week that lists it in `open`, and only while the day is ahead (or today with nothing done yet)."""
    if sport not in TEAM or sport not in w.get("open", []) or DAYS[dd.weekday()] not in TEAM[sport]["days"] or dd < today:
        return False
    return dd > today or not (any(day(r) == dd for r in RUNS) or any(date.fromisoformat(a["start_local"][:10]) == dd for a in OTHER))


HEAVY_REPS = 8  # leg-day sets of up to this many reps count as "heavy" in the leg-days table (the programme's main lifts are 4–6)


def leg_rx_rows():
    """The "A by phase" table, in the order of plan.json → leg_rx. Light is set by the weight rather than the feel: 4 RIR is hard to tell."""
    rows = [(p.name, *p.leg_rx) for p in map(PHASES.get, PLAN.get("leg_rx", {}))]
    return [[escape(name), f"{sets} × {reps} @ {rir} RIR", f"2 × {reps} @ 3+ RIR, heavy-day weights"] for name, sets, reps, rir in rows]


def leg_programme():
    """The leg strength programme (How it works tab) and what Hevy says you did: (html, chart series).
    Only with leg routines in the plan (plan.json → leg_routines)."""
    if not LEG_ROUTINES:
        return "", []
    legs = [x for x in STRENGTH if x["leg"]]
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
    since = date.fromisoformat(legs[0]["date"]).strftime("%b %Y") if legs else ""
    last = f', last on {date.fromisoformat(legs[-1]["date"]).strftime("%-d %b")}' if legs else ""

    lt = PLAN.get("legs_text", {})  # plan.json → legs_text: the programme's own words (intro, phases table, light rows, boxes)
    routines = "\n".join(routine_html(r["name"], r["when"], r["ex"], r.get("intro", ""), r.get("after", "")) for r in LEG_ROUTINES)
    html = f"""<h2 id="legs">Strength: the leg programme</h2>
{f'<p class="sub">{lt["intro"]}</p>' if lt.get("intro") else ""}
<div class="grid two">
{routines}
</div>
<div class="card"><h3>Through the season</h3>
{table(["Phase", "A · heavy", "B · short", "Notes"], lt.get("phases", []))}</div>
<div class="card" id="leg-rx"><h3>A by phase: sets × reps @ RIR</h3><p class="desc">What the plan's leg-day labels mean. RIR = reps in reserve, the clean reps you could still do when you stop the set (3 RIR ≈ RPE 7). Light = 2 sets with the weights of the last heavy session, stopping with 3 or more clean reps left: no need to tell 3 from 4, just stay clearly away from 2.</p>
{table(["Phase", "Heavy", "Light"], leg_rx_rows())}</div>
<div class="card"><h3>Heavy vs light A</h3><p class="desc">Each week's A is marked heavy or light on the plan. Light keeps the strength while the legs freshen up; it never builds it.</p>
{table(["", "Heavy", "Light"], lt.get("light", []))}</div>
<div class="grid two">
{"".join(box(b["kind"], b["title"], b["html"].replace("{since}", since)) + "\n" for b in lt.get("boxes", []))}</div>
<div class="card"><h3>Your leg days ({GYM_APP})</h3><p class="desc">{len(legs)} leg sessions since {since}{last}. "Heavy" means the weight, not the effort: a weight you can only lift {HEAVY_REPS} times or fewer.
A set of 15 to failure is all-out but not heavy. The programme's main lifts are 4–6.</p>
{table(["Date", "Session", "Heaviest sets", "Leg sets", f"Sets ≤ {HEAVY_REPS} reps", "Median reps"], rows, num_cols=(3, 4, 5))}</div>
{card("c-lifts", "Heaviest set per session", f"Last 12 months: leg lifts done in 3+ sessions, as logged in {GYM_APP} (dumbbell weights as the app records them). Hover for the reps.") if series else ""}"""
    return html, series


def block_went(block, rng, this_monday, end):
    """'How it went' card for a block that has started (plan.html → How the blocks went), from the data up to `end`."""
    ws = block.weeks
    s0 = date.fromisoformat(ws[0]["start"])
    s1 = min(date.fromisoformat(ws[-1]["start"]) + timedelta(days=7), end + timedelta(days=1))  # exclusive
    done_w = [w for w in ws if w["start"] <= this_monday]
    wk = weekly_km()
    km_d = sum(wk.get(date.fromisoformat(w["start"]), (0,))[0] for w in done_w)
    km_p = sum(w["km"] for w in done_w)
    runs = [r for r in RUNS if s0 <= day(r) < s1]
    plan_runs = sum(1 for w in done_w for d in w["days"].values() for s in d if s and s["t"] in RUN_SESSIONS)
    q_p = sum(1 for w in done_w for d in w["days"].values() for s in d if s and s["t"] == "quality")
    q_d = sum(1 for r in runs if r["type"] in ("intervals", "tempo"))
    easy = [r for r in runs if r["type"] in ("easy", "steady", "long") and r.get("easy_share") is not None]
    n_easy = sum(1 for r in easy if r["easy_share"] >= EASY_SHARE)
    split = [0.0, 0.0, 0.0]
    for e in load_events():
        if s0 <= e[0] < s1:
            split = [a + b for a, b in zip(split, e[3])]
    mix = mix_bars(block.phase.targets, [100 * x / sum(split) for x in split]) if sum(split) else ""
    hist = v150_weekly()
    v = [(w["start"], hist[w["start"]]) for w in done_w if hist.get(w["start"])]
    v150 = (f' · pace at {REF_HR} bpm {v150_txt(v[0][0], v[0][1])} → {v150_txt(v[-1][0], v[-1][1])}' if len(v) > 1 else "")
    revs = [r for r in REVIEWS if any(x in r["weeks"] for x in (w["start"] for w in ws))]
    scores = [review_score(r["weeks"], date.fromisoformat(r["date"])) for r in revs]
    scores = [s["score"] if isinstance(s, dict) else s for s in scores]
    scores = [s for s in scores if s is not None]
    rv = (f' · reviews: ' + ", ".join(f'<a href="reviews.html#r-{r["date"]}">{date.fromisoformat(r["date"]).strftime("%-d %b")}</a>' for r in sorted(revs, key=lambda r: r["date"]))
          + (f' (mean score {st.mean(scores):.0f})' if scores else "")) if revs else ""
    status = "done" if s1 > date.fromisoformat(ws[-1]["start"]) + timedelta(days=6) else f"week {len(done_w)} of {len(ws)}, so far"
    return (f'<div class="card" id="went-{block.slug}"><h3>{escape(block.name)} · {rng} <span class="small">{status}</span></h3>'
            f'<p class="desc">{dist_txt(km_d, ".0f", False)} / {dist_txt(km_p, "g")} · {len(runs)} / {plan_runs} runs'
            + (f' · quality {q_d} / {q_p}' if q_p else "")
            + (f' · easy runs {n_easy} of {len(easy)}' if easy else "") + f'{v150}{rv} · <a href="#blk-{block.slug}">plan ↑</a></p>{mix}</div>')


COACHING_MD = Path(__file__).resolve().parents[2] / "docs" / "coaching.md"


def coaching_sources():
    """The research list: the "## Sources" section of docs/coaching.md (one "- **Topic:** citations" line each), as <li>s.
    One list for the coach and the page, so they can't drift apart."""
    md = COACHING_MD.read_text()
    sec = md.split("\n## Sources\n", 1)[1].split("\n## ", 1)[0] if "\n## Sources\n" in md else ""
    rich_md = lambda t: re.sub(r"\*([^*]+)\*", r"<i>\1</i>", re.sub(r"\*\*([^*]+)\*\*", r"\1", escape(t)))
    return "\n".join(f"<li>{rich_md(line[2:])}</li>" for line in sec.splitlines() if line.startswith("- "))


def next_phase(w):
    """' · next: 10K block from 9 Nov (one quality session a week)': the phase that starts with week w."""
    p = PHASES.get(w["phase"])
    return (f' · next: <b>{p.name}</b> from {date.fromisoformat(w["start"]).strftime("%-d %b")}'
            + (f" ({p.desc[0].lower() + p.desc[1:]})" if p.desc else ""))


def plan_page():
    weeks = PLAN["weeks"]
    if not weeks:  # no plan yet (data/plan.json): the sports-plan skill writes one
        return page("plan.html", "Training plan", "The training plan, week by week.",
                    '<h1>Training plan</h1><p class="lede">No plan yet. Ask the agent for one (“I want a plan for my half in March”): '
                    'it drafts it with you from your last weeks of running, your goal and the days you can run, and writes it here once you agree. '
                    'Until then, every analysis page works from the runs. <a href="guide.html">What you can ask</a>.</p>',
                    {}, "", UPDATED)
    wk_actual = weekly_km()
    end = date.fromisoformat(UPDATED)
    actual, cats = [], []
    for w in weeks:
        s0 = date.fromisoformat(w["start"])
        cats.append({"key": w["start"], "label": s0.strftime("%-d %b") if s0.day <= 7 else "",
                     "title": f"Week of {s0.strftime('%-d %b %Y')} · {PHASES.get(w['phase']).name}"})
        actual.append(round(wk_actual[s0][0], 1) if s0 in wk_actual and s0 <= end else 0)
    phase_series = [{"name": p.name, "color": COLOURS[i % len(COLOURS)], "values": [w["km"] if w["phase"] == p.key else 0 for w in weeks]}
                    for i, p in enumerate(PHASES.used())]
    long_pts = [{"x": ms(w["start"]), "y": w["long_km"], "title": f"Week of {w['start']}", "label": "planned longest run"} for w in weeks]
    long_done = []  # longest run actually run in each week so far (0 for a week without runs)
    for w in weeks:
        s0 = date.fromisoformat(w["start"])
        if s0 > end:
            break
        km = max(((r.get("distance") or 0) / 1000 for r in RUNS if s0 <= day(r) < s0 + timedelta(days=7)), default=0)
        long_done.append({"x": ms(w["start"]), "y": round(km, 1), "title": f"Week of {w['start']}", "label": "longest run"})

    row_html = {}
    this_monday = (end - timedelta(days=end.weekday())).isoformat()
    now_monday = (TODAY - timedelta(days=TODAY.weekday())).isoformat()  # the real week, however old the last data is
    last_monday = (date.fromisoformat(this_monday) - timedelta(days=7)).isoformat()
    reviewed = {wk: r for r in reversed(REVIEWS) for wk in r["weeks"]}  # newest review wins
    for w in weeks:
        days = week_days(w)
        s0 = date.fromisoformat(w["start"])
        cells = []
        for i, d in enumerate(DAYS):
            planned = [x for x in days[d] if x["t"] != "rest"]
            cell = "".join(chip(x) for x in planned) or '<span class="small">–</span>'
            dd = s0 + timedelta(days=i)
            for d_, x_, km_, ref_ in planned_spikes():  # a planned run longer than recent runs (Frandsen et al. 2025)
                if d_ == dd and x_ in planned:
                    cell += f'<span class="pill tag-body" title="{spike_txt(km_, ref_)}">+{spike_pct(km_, ref_)}% vs 30 d</span>'

            if dd <= end:
                cell += day_done(dd, planned, end)
            cell += race_link(dd)
            for sp in TEAM:
                if team_open(w, sp, dd, end):
                    sw = PLAN.get("swaps", {}).get(sp, {}).get("pill", {})  # plan.json → swaps → <sport>: how a week takes it
                    swap = sw.get(PHASES.get(w["phase"]).swap_key, f"{TEAM[sp]['label'].lower()} instead of this run")
                    cell += f'<span class="pill" title="{swap}">or {TEAM[sp]["label"].lower()}</span>'
            cells.append(cell)
        pills = (' <span class="pill">easier</span>' if w["deload"] else "") + (' <span class="pill">race</span>' if w["tag"] == "race" else "") + \
                (' <span class="pill">decision</span>' if w["tag"] == "decision" else "") + \
                (f' <span class="pill">{escape(WEEK_LABELS[w["label"]])}</span>' if w.get("label") else "")
        now = ' class="now"' if w["start"] == now_monday else ""
        done_km = f"{dist_txt(wk_actual[s0][0], '.0f', False)} / " if s0 <= end and s0 in wk_actual else ("0 / " if s0 <= end else "")
        rv = reviewed.get(w["start"])
        score = (f' <a class="nolink" href="reviews.html#r-{rv["date"]}" title="the {fdate(rv["date"])} review">{score_badge(review_score([w["start"]], end))}</a>'
                 if rv else "")
        row_html[w["start"]] = (
            (f'<tr class="now" id="this-week" data-toc="This week · {s0.strftime("%-d %b")}" data-toc-first>' if now else "<tr>") + f'<td>{s0.strftime("%-d %b")}{pills}<div class="small">{done_km}{dist_txt(w["km"])}</div>{score}</td>'
            + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
            + (f'<tr{now}><td></td><td colspan="7" class="small"><div class="wnote-wrap">{week_note(w)}</div></td></tr>' if w["note"] else "")
            )
    # Last week, this week and everything after are open; earlier weeks fold away per block.
    head = "<tr><th>Week</th>" + "".join(f"<th>{d}</th>" for d in DAY_NAMES) + "</tr>"

    def plan_table(ws):
        return f'<div class="tablewrap"><table class="plan"><thead>{head}</thead><tbody>{"".join(row_html[w["start"]] for w in ws)}</tbody></table></div>'

    def km_so_far(ws):
        done = [w for w in ws if w["start"] <= this_monday]
        return sum(wk_actual.get(date.fromisoformat(w["start"]), (0,))[0] for w in done), sum(w["km"] for w in done)

    phase_html = went_html = ""
    for block in PHASES.blocks():
        p, ws, label = block.phase, block.weeks, block.name
        rng = f'{date.fromisoformat(ws[0]["start"]).strftime("%-d %b")} – {(date.fromisoformat(ws[-1]["start"]) + timedelta(days=6)).strftime("%-d %b %Y")}'
        lt = p.targets
        started = ws[0]["start"] <= this_monday
        info = (f'{escape(p.desc) + ". " if p.desc else ""}{len(ws)} week{"s" if len(ws) > 1 else ""}, {dist_txt(min(w["km"] for w in ws), "g", False)}–{dist_txt(max(w["km"] for w in ws), "g", False)} {DIST_U}/week, long run up to {dist_txt(max((w["long_km"] for w in ws if w["tag"] != "race"), default=0), "g")}. '
                f'Load target: low aerobic {lt["low"][0]}–{lt["low"][1]}%, high {lt["high"][0]}–{lt["high"][1]}%, anaerobic {lt["anaerobic"][0]}–{lt["anaerobic"][1]}%{" (the base phase\'s: the plan sets none here)" if p.assumed else ""}.'
                + (f' <a href="#went-{block.slug}">How it went →</a>' if started else ""))
        if started:
            went_html += block_went(block, rng, this_monday, end)
        past, open_ = [w for w in ws if w["start"] < last_monday], [w for w in ws if w["start"] >= last_monday]
        if not open_:
            done, planned = km_so_far(ws)
            phase_html += (f'<details class="card blk" id="blk-{block.slug}" data-toc="{escape(label)}"><summary><b>{escape(label)} · {rng}</b> <span class="small">{len(ws)} week{"s" if len(ws) > 1 else ""} · {done:.0f} / {dist_txt(planned, "g")}</span></summary>'
                           f'<p class="desc">{info}</p>{plan_table(ws)}</details>')
            continue
        fold = ""
        if past:
            done, planned = km_so_far(past)
            n = f'{len(past)} earlier week{"s" if len(past) > 1 else ""}'
            fold = f'<details class="earlier"><summary>{n} ({date.fromisoformat(past[0]["start"]).strftime("%-d %b")}' + \
                   (f' – {date.fromisoformat(past[-1]["start"]).strftime("%-d %b")}' if len(past) > 1 else "") + f') · {done:.0f} / {dist_txt(planned, "g")}</summary>{plan_table(past)}</details>'
        phase_html += f'<div class="card" id="blk-{block.slug}" data-toc="{escape(label)}"><h3>{escape(label)} · {rng}</h3><p class="desc">{info}</p>{fold}{plan_table(open_)}</div>'

    # where you are: phase, week in phase, block km so far, what comes next
    cur = next((w for w in weeks if w["start"] == now_monday), None)
    where = ""
    if cur:
        block = PHASES.block_of(cur)
        ph = block.weeks
        d, p = km_so_far(ph)
        nxt = next((w for w in weeks if w["start"] > ph[-1]["start"]), None)
        where = (f'<p class="where"><b>{block.name} · week {ph.index(cur) + 1} of {len(ph)}</b> · block so far {d:.0f} / {dist_txt(p, "g")}'
                 + (next_phase(nxt) if nxt else "")
                 + "</p>")
    if (n_sp := len(planned_spikes())):  # docs/metrics.md → Spikes
        where += (f'<p class="small"><span class="pill tag-body">+% vs 30 d</span> marks {n_sp} planned run{"s" if n_sp > 1 else ""} more than '
                  f'{SPIKE_OVER:.0%} longer than the longest run of the previous {SPIKE_DAYS} days. Such runs went with ~1.6× the injury rate, '
                  'more than double the distance with ~2.3× (Frandsen et al. 2025, 5,205 runners): step long runs up gradually, and take '
                  'it easy around the spikes you keep, such as races.</p>')

    def template_week(d):
        return '<div class="wk">' + "".join(f'<div class="d"><div class="dn">{n}</div>{"".join(chip(x) for x in d[k])}</div>'
                                            for k, n in zip(DAYS, DAY_NAMES)) + "</div>"

    tp = PLAN.get("templates") or {}  # plan.json → templates: typical weeks {key, title, desc, id?, days}
    templates_html = ((f'<h3>{"Two" if len(tp.get("weeks", [])) == 2 else "Typical"} week templates</h3>\n<p class="sub">{tp.get("intro", "")}</p>\n' if tp.get("weeks") else "")
                      + "\n".join(f'<div class="card"{f" id=\"{w["id"]}\"" if w.get("id") else ""}><h3>{escape(w["title"])}</h3><p class="desc">{w["desc"]}</p>{template_week(w["days"])}</div>'
                                   for w in tp.get("weeks", [])) + ("\n" if tp.get("weeks") else ""))
    fit = HEALTH["fitness"] or {}
    goals = "".join(f'<span class="goal"><b>{escape(g["race"])}</b> · {escape(g["date"])} · target {escape(g.get("target", "–"))}</span>' for g in RACES_DOC["goals"])
    pace_rows = PLAN.get("paces", {}).get("rows", [])
    legs_html, lifts = leg_programme()
    data = {"cats": cats, "phases": phase_series, "actual": actual, "long": long_pts, "longDone": long_done, "lifts": lifts}
    fb_note = "".join(" " + PLAN["swaps"][sp]["note"] for sp in TEAM if PLAN.get("swaps", {}).get(sp, {}).get("note"))  # plan.json → swaps → <sport> → note
    body = f"""
<h1>Training plan · {date.fromisoformat(weeks[0]["start"]).strftime("%b %Y")} – {date.fromisoformat(weeks[-1]["start"]).strftime("%b %Y")}</h1>
{f'<p class="lede">{PLAN["intro"]}</p>' if PLAN.get("intro") else ""}
<div class="goals">{goals}</div>

<div class="toggle tabs" role="tablist"><button data-tab="weeks" class="on">Weeks</button><button data-tab="how">How it works</button></div>
<section data-tab="weeks">
{where}
<h2>Volume</h2>
<div class="grid two">
{card("c-plan", f"Planned {DIST_U} per week, by phase", "Bars are the plan; black dots are what you actually ran (filled in at each refresh).")}
{card("c-long", "Longest run per week", f"Planned long run (or race) distance: up ~{dist_txt(1, 'g', False)}–{dist_txt(2, 'g')} per week, with easier weeks in between. The dark line is your longest run each week so far.")}
</div>

<h2>Week by week</h2>
<p class="sub">The highlighted row is the current week; ✓ marks what you did (runs: {DIST_U} · median HR); ✗ a missed run{' or ' + team_txt() if TEAM else ''}, or a leg session not done that week; and the week's {DIST_U} read done / planned. "Easier" weeks are deloads.{fb_note}</p>
{phase_html}
<h2>How the blocks went</h2>
<p class="sub">Each block so far against its plan: {DIST_U} and runs, quality sessions, easy runs that stayed easy (≥ {round(EASY_SHARE * 100)}% of the time ≤ {LT1}),
the block's load mix against its targets ({RUNS_PLUS}), pace at {REF_HR} bpm from the first to the last week, and the reviews that covered it.</p>
{went_html}
</section>
<section data-tab="how" hidden>
<h2>The idea</h2>
<div class="grid two">
{"\n".join(box(b["kind"], b["title"], b["html"]) for b in PLAN.get("idea", []))}
</div>
{templates_html}
<h2>Paces and zones</h2>
<div class="card"><p class="desc">{PLAN.get("paces", {}).get("note", "").format(vo2max=fit.get("vo2max", "–"), threshold_pace=fit.get("threshold_pace", "–"))}</p>
{table(["Effort", "Pace (min/km)", "Heart rate", "Used for"], pace_rows)}</div>

{legs_html}

<h2>Rules for adjusting</h2>
<div class="grid two">
{"\n".join(box(b["kind"], b["title"], b["html"]) for b in PLAN.get("rules", []))}
</div>
{box("tip", "What to cut first (a guide)", "<p>When a week needs less intensity, this is where to start. It's a <b>suggestion to talk through at the review</b>, not an automatic rule; the pain and readiness rules above still come first.</p><div class=\"cutguide\">" + table(["Why cut", "Cut first"], [
    [f"<b>{a}</b>", f'{b}<br><span class="small">{c}</span>'] for a, b, c in [
        ("Low aerobic short", "Quality session → easy run", "Strides barely move the 28-day mix; a threshold session is one of its biggest high-aerobic items"),
        ("Anaerobic over", "Strides or fast reps, keep threshold work", "Threshold reps count mostly as high aerobic" + (f"; {team_txt()} {'is' if len(TEAM) == 1 else 'are'} the main anaerobic driver" if TEAM else "")),
        ("Tired (HRV, resting HR, sleep)", "Quality session, keep the strides", "Strides cost almost no recovery, hard minutes do"),
        ("Pain: calves, Achilles, hamstrings, feet", "Both", "Strides are high-force")]]) + "</div><p>Before cutting: if the shortfall comes from one session about to leave the 28-day window and the last 7 days look fine, enforce the easy runs instead. In the 10K and half blocks, avoid cutting quality two weeks in a row: those are the race-specific sessions.</p>")}

<h2>Where this comes from</h2>
<div class="card"><ul class="small">
{coaching_sources()}
{slot("plan.html", "sources")}</ul>
<p class="small">A general plan based on your data and the research above, not a medical prescription. Adjust to how you feel.</p></div>
</section>
"""
    script = r"""
const ymaxPlan=Math.max(...DATA.cats.map((_,i)=>DATA.phases.reduce((a,s)=>a+s.values[i],0)),...DATA.actual)*1.1;
barChart($('#c-plan'),{height:260,cats:DATA.cats,series:DATA.phases,y:{fmt:'km',max:ymaxPlan},ml:48});
(function(){const root=$('#c-plan');const draw=()=>{const svg=root.querySelector('svg');if(!svg||svg.querySelector('.actual'))return;
  const vb=svg.viewBox.baseVal,W=vb.width,H=vb.height,m={l:48,r:8,t:10,b:28},n=DATA.cats.length,slot=(W-m.l-m.r)/n,Y=v=>H-m.b-v/ymaxPlan*(H-m.t-m.b);
  DATA.actual.forEach((v,i)=>{if(!v)return;const c=el('circle',{class:'actual',cx:m.l+slot*i+slot/2,cy:Y(v),r:5,style:'fill:var(--ink);stroke:var(--card);stroke-width:2'},svg);
    c.addEventListener('mousemove',ev=>showTip(ev,DATA.cats[i].title,[{value:FMT.km(v),label:'actual'},{value:FMT.km(DATA.phases.reduce((a,s)=>a+s.values[i],0)),label:'planned'}]));
    c.addEventListener('mouseleave',hideTip)})};
  new ResizeObserver(()=>setTimeout(draw,0)).observe(root);setTimeout(draw,0)})();
if(DATA.lifts.length)lineChart($('#c-lifts'),{height:240,x:{type:'time'},y:{fmt:'int',title:'kg'},series:DATA.lifts,crosshair:true});
lineChart($('#c-long'),{height:220,x:{type:'time'},y:{fmt:'km',min:0},series:[{name:'Planned',color:'var(--s3)',points:DATA.long,dots:true,r:3.5},
  {name:'Ran',color:'var(--ink)',points:DATA.longDone,dots:true,r:4,width:2}],crosshair:true});
"""
    return page("plan.html", "Training plan", PLAN.get("description", "The training plan, week by week."), body, data, script, UPDATED)
