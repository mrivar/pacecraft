"""Example plugin: a skill progression (handstand, pull-up, pistol squat…) read from Hevy, on the Strength page.

An example to copy, not a plugin the engine maintains: copy it into your project's plugins/, change what you need, and
add it to config.json → plugins ("plugins/skill_progression.py"). Needs the strength module (Hevy). docs/plugins.md →
Examples.

Each ladder is a file data/progressions/<name>.json (schema: schemas/progression.json; example:
examples/data/progressions/handstand.json): steps, each with its Hevy exercises and a test read from the logs, plus the
texts around them. A ladder attaches to the strength routine whose key is its `routine` (strength_plans.json: the
routine "Handstand" has the key "handstand"):
- the routine's row named `current_row` ("Your current step") becomes the current step;
- under the rows: the steps, the current one marked, then the checks and the going-back rule;
- a second card shown with the routine: week N, sessions this week vs the aim, one chart per step against its test.

Tests: `auto` = [[exercise, "dur" | "reps", value, sets]]: met in a session when `sets` working sets of that exercise
reach `value` seconds or reps; a step is passed when every test is met on `pass_days` different days. The current step
is the highest one logged in the last `current_days` days.
"""

import json
from collections import defaultdict
from datetime import date, timedelta

from pages.api import DATA, STRENGTH, UPDATED, chart, escape, ms, para, pick, pill, small, table

REQUIRES = 1  # the plugin API version this was written for (docs/plugins.md)


def ladders():
    """Every data/progressions/*.json, by name (the file name without .json)."""
    folder = DATA / "progressions"
    return {f.stem: json.loads(f.read_text()) for f in sorted(folder.glob("*.json"))} if folder.exists() else {}


def nth_best(e, kind, n):
    """The n-th best set of one exercise in one session (seconds or reps), or None."""
    vals = sorted(((s[2] if kind == "dur" else s[1]) or 0 for s in e["sets"]), reverse=True)
    return vals[n - 1] if len(vals) >= n and vals[n - 1] else None


def fmt(kind, v):
    return f'{v:g}"' if kind == "dur" else f"{v:g}"


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def progress(L, name):
    """Per step: sessions, last day, days the test was met, best values; plus the current step, weeks and charts."""
    alias, start = L.get("aliases", {}), L["start"]
    log = defaultdict(list)  # exercise → [(date, exercise dict)]
    for x in STRENGTH:
        if x["date"] >= start:
            for e in x["exercises"]:
                log[alias.get(e["name"], e["name"])].append((x["date"], e))
    end = date.fromisoformat(UPDATED)
    recent = (end - timedelta(days=L.get("current_days", 28))).isoformat()
    last_n = max((s["n"] for s in L["steps"] if s["ex"]), default=0)
    steps, current = [], min((s["n"] for s in L["steps"] if s["ex"]), default=0)
    for s in L["steps"]:
        names = {alias.get(n, n) for n in s["ex"]}
        days = sorted({d for n in names for d, _ in log.get(n, [])})
        if days and days[-1] >= recent and s["n"] <= last_n:
            current = max(current, s["n"])
        met = None
        if s["auto"]:
            per = [{d for d, e in log.get(ex, []) if (nth_best(e, kind, k) or 0) >= v} for ex, kind, v, k in s["auto"]]
            met = sorted(set.intersection(*per))
        best = [(ex, kind, max((nth_best(e, kind, k) or 0 for _, e in log.get(ex, [])), default=0), v, k) for ex, kind, v, k in s["auto"]]
        top = max((nth_best(e, "dur", 1) or 0 for _, e in log.get(s["ex"][0], [])), default=0) if s.get("stages") else None
        steps.append({**s, "sessions": len(days), "last": days[-1] if days else None, "met": met, "best": best, "top": top})
    cur = next(x for x in steps if x["n"] == current)
    ready = cur["met"] is not None and len(cur["met"]) >= L.get("pass_days", 2)
    all_ex = {alias.get(n, n) for s in L["steps"] for n in s["ex"]}
    practice = {d for n in all_ex for d, _ in log.get(n, [])}
    monday = lambda d: d - timedelta(days=d.weekday())
    w0, weeks = monday(date.fromisoformat(start)), []
    while w0 <= monday(end):
        weeks.append((w0, sum(1 for d in practice if w0.isoformat() <= d < (w0 + timedelta(days=7)).isoformat())))
        w0 += timedelta(days=7)
    # one chart per step as they come (every step with logs, plus the current one): the test value per session (e.g. the
    # 3rd-best hold when the test is 3 × 60") against the target, plus the longest set
    cols, charts = ["var(--s1)", "var(--s2)", "var(--s3)"], []
    for s in L["steps"]:
        if not s["auto"] or not (s["n"] == current or any(log.get(ex) for ex, *_ in s["auto"])):
            continue
        series, hl, unit = [], [], "seconds"
        for (ex, kind, v, k), col in zip(s["auto"], cols):
            unit = "seconds" if kind == "dur" else "reps"
            short = ex.split(" – ")[-1]
            series.append({"name": f"{short}: {'best' if k == 1 else f'{k} sets, the {ordinal(k)}-best'}", "color": col, "dots": True, "r": 5,
                           "points": [{"x": ms(d), "y": nth_best(e, kind, k) or 0, "title": date.fromisoformat(d).strftime("%a %-d %b"),
                                       "label": " · ".join(fmt(kind, (q[2] if kind == "dur" else q[1]) or 0) for q in e["sets"])} for d, e in log.get(ex, [])]})
            if k > 1:
                series.append({"name": f"{short}: longest set", "color": col, "line": False, "dots": True, "hollow": True, "r": 6, "back": True, "noTip": True,
                               "points": [{"x": ms(d), "y": nth_best(e, kind, 1) or 0} for d, e in log.get(ex, [])]})
            hl.append({"y": v, "text": f"test {fmt(kind, v)}" + (f" ×{k}" if k > 1 else "")})
        charts.append({"n": s["n"], "name": s["name"], "series": series, "hlines": hl, "unit": unit})
    xmax = max(ms(UPDATED), ms((date.fromisoformat(start) + timedelta(days=13)).isoformat()))
    prereq_best = {ex: max((nth_best(e, "dur", 1) or nth_best(e, "reps", 1) or 0 for _, e in log.get(alias.get(ex, ex), [])), default=0)
                   for _, ex, _ in L.get("prereqs", []) if ex}
    return {"id": name, "steps": steps, "prereq_best": prereq_best, "current": current, "ready": ready, "weeks": weeks, "days": len(practice),
            "chart": {"steps": charts, "current": current, "xmin": ms((date.fromisoformat(start) - timedelta(days=1)).isoformat()), "xmax": xmax}}


def steps_html(L, p):
    """The ladder under the routine's rows: steps with what to do, the Hevy exercise and the test; the current one marked."""
    rows = []
    for s in p["steps"]:
        mark = " " + pill("← you" + (" · ready to move on" if p["ready"] else ""), "test") if s["n"] == p["current"] else ""
        hevy = " · ".join(f"<i>{escape(n)}</i>" for n in s["ex"] if n not in L.get("aliases", {})) or "–"
        rows.append([f'<b>{s["n"]}</b>', f'<b>{escape(s["name"])}</b>{mark}<br>' + small(s["do"] + (f"<br>Hevy: {hevy}" if s["ex"] else "")),
                     escape(s["test"])])
    best_of = p["prereq_best"]
    pre = "".join(f"<li>{'✓ ' if ex and sec and best_of.get(ex, 0) >= sec else ''}{escape(t)}"
                  + (" " + small(f'(best {best_of[ex]:g}")') if ex and best_of.get(ex) else "") + "</li>" for t, ex, sec in L.get("prereqs", []))
    pass_note = f', {L["pass_note"]}' if L.get("pass_note") else ""
    return (para(f'<b>Progression</b>: move on when the test is met on {L.get("pass_days", 2)} different days{pass_note}.', "routine")
            + table(["#", "Step, what to do, Hevy exercise", "Test to move on"], rows)
            + (para(f'<b>{escape(L.get("prereqs_title", "Checks"))}</b>:', "routine") + f"<ul>{pre}</ul>" if pre else "")
            + (para(L["going_back"], "routine") if L.get("going_back") else ""))


def progress_html(L, p):
    """The second card: where you are, the chart per step, and per step its sessions, best and days passed."""
    if not p["days"]:
        return para(f'No {escape(L["title"].lower())} sets in Hevy yet.', "routine")
    cur, need = next(s for s in p["steps"] if s["n"] == p["current"]), L.get("pass_days", 2)
    rows = []
    for s in p["steps"]:
        if not s["ex"]:
            continue
        best = "<br>".join(f'{fmt(kind, b) if b else "–"} of {fmt(kind, v)}' + (f" ×{k}" if k > 1 else "") for _, kind, b, v, k in s["best"]) or "–"
        if s.get("stages") and s["top"]:
            best += f'<br>longest {s["top"]:g}"'
        met = f'{len(s["met"])}/{need}' if s["met"] is not None else "–"
        b0, b1 = ("<b>", "</b>") if s["n"] == p["current"] else ("", "")
        sub = f'{s["sessions"]} session{"s" if s["sessions"] != 1 else ""}' + (f', last {date.fromisoformat(s["last"]).strftime("%-d %b")}' if s["last"] else "")
        rows.append([f'{b0}{s["n"]}. {escape(s["name"])}{b1}<br>' + small(sub), best, met])
    flag = "<b>ready to move on</b>" + (f' ({escape(L["ready_note"])})' if L.get("ready_note") else "") if p["ready"] else "not yet"
    wk, start = p["weeks"], date.fromisoformat(L["start"])
    per_week = sum(n for _, n in wk) / len(wk) if wk else 0
    aim = f' (aim {escape(L["aim_per_week"])})' if L.get("aim_per_week") else ""
    return (para(f'Week {len(wk)} since {start.strftime("%-d %b")}. Step <b>{cur["n"]}. {escape(cur["name"])}</b>, test {flag}. '
                 f'This week <b>{wk[-1][1]}</b> session{"s" if wk[-1][1] != 1 else ""}{aim}'
                 + (f", {per_week:.1f} a week on average." if len(wk) > 1 else "."), "routine")
            + para("Each step per session against its test (the grey line); a tab appears for each step as you start it, the current one open. Hover a dot for every set.", "small")
            + pick(f'sp{p["id"]}', [(c["n"], f'{c["n"]}. {escape(c["name"])}') for c in p["chart"]["steps"]], on=p["current"], label="Step")
            + chart(f'c-sp-{p["id"]}')
            + table(["Step", "Best session", "Test passed"], rows, num_cols=(2,))
            + para(f'Current step = the highest one logged in the last {L.get("current_days", 28)} days. Best = the best session for the test '
                   f'against the test (30" of 60" ×3 = the 3rd-best hold of the best session was 30"). Test passed = days the test was met, '
                   f'of the {need} needed to move on. Counted from {start.strftime("%-d %b %Y")}'
                   + "".join(f"; <i>{escape(old)}</i> counts as <i>{escape(new)}</i>" for old, new in L.get("aliases", {}).items()) + ".", "small"))


SCRIPT = r"""// skill progressions: one tab per step as they come, the current step first shown
for(const [id,P] of Object.entries(DATA.progressions||{})){const box=$('#c-sp-'+id);if(!box)continue;
  const bs=[...document.querySelectorAll('.sp'+id+'pick button')];
  const draw=n=>{const c=P.steps.find(c=>c.n===n);bs.forEach(b=>b.classList.toggle('on',+b.dataset['sp'+id]===n));
    if(!c||!c.series.some(s=>s.points.length)){box.innerHTML='<p class="small">Nothing logged for this step yet.</p>';return}
    fresh(box,h=>lineChart(h,{height:200,x:{type:'time',min:P.xmin,max:P.xmax},y:{fmt:'int',min:0,title:c.unit},
      series:c.series,hlines:c.hlines,legend:c.series.length>1}))};
  bs.forEach(b=>b.onclick=()=>draw(+b.dataset['sp'+id]));draw(P.current)}
"""


def routine_hook(name, L):
    def hook(r, api):
        p = progress(L, name)
        cur = next(s for s in p["steps"] if s["n"] == p["current"])
        note = f'step {cur["n"]}, {cur["name"].lower()}: see the steps below' + (f'; {L["current_note"]}' if L.get("current_note") else "")
        ex = [(e, sr, note) if e == L.get("current_row") else (e, sr, n) for e, sr, n in r["ex"]]
        return {"ex": ex, "after": steps_html(L, p), "cards": [(f'{L["title"]} progress', progress_html(L, p))],
                "data": {"progressions": {**_charts, name: p["chart"]}}, "script": SCRIPT if not _charts else ""}
    return hook


_charts = {}  # ladders already drawn on this page: one shared DATA.progressions and one copy of the script
ROUTINES = {}
for _name, _L in ladders().items():
    _h = routine_hook(_name, _L)

    def _hook(r, api, _h=_h, _name=_name):
        out = _h(r, api)
        _charts[_name] = out["data"]["progressions"][_name]
        return out
    ROUTINES[_L["routine"]] = _hook
