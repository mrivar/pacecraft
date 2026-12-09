"""Example plugin: daily scores (a pain, soreness, fatigue…) as charts with a limit line, on the Recovery page.

An example to copy, not a plugin the engine maintains: copy it into your project's plugins/, change what you need, and
add it to config.json → plugins ("plugins/daily_score.py"). docs/plugins.md → Examples.

Data: data/scores.json (schema: schemas/scores.json), one entry per score:

    {"knee": {"label": "Right knee", "what": "Morning pain, 0–10", "scale": 10, "limit": 3,
              "rule": "3/10 or more after a session → next day easy, no jumps",
              "missing": 0, "days": [{"date": "2026-12-01", "score": 2, "note": "after the long run"}]}}

The agent writes it when the athlete reports a score in conversation (docs/coaching.md → Pain: ask, log, follow up),
or a script fills it from an app (examples/scripts/habitify_scores.py). The run review reads the same file: a score at
or above its limit since the last review is asked about, and linked to the pain's observation.
"""

import json
from datetime import date, timedelta

REQUIRES = 1  # the plugin API version this was written for (docs/plugins.md)

PAGE, SLOT = "recovery.html", "after-sleep"  # where the charts go: `python3 build/build.py --slots` lists the places


def load_scores(api):
    """data/scores.json, each score's days filled up to the data date: a day with no entry counts as `missing`
    (e.g. 0 when "not logged" means "no pain"), or stays a gap when `missing` is null or absent."""
    f = api.DATA / "scores.json"
    scores = json.loads(f.read_text()) if f.exists() else {}
    end = date.fromisoformat(api.UPDATED)
    for s in scores.values():
        logged = {d["date"]: d for d in s.get("days", [])}
        if not logged:
            s["filled"] = []
            continue
        d0 = date.fromisoformat(min(logged))
        days = [(d0 + timedelta(days=i)).isoformat() for i in range(max((end - d0).days, 0) + 1)]
        s["filled"] = [logged.get(d, {"date": d, "score": s.get("missing"), "missing": True}) for d in days]
    return {k: s for k, s in scores.items() if s["filled"]}


def score_card(api, key, s):
    """One score: a sentence on the last 7 days, the rule, and a bar chart with the limit."""
    days, limit, scale = s["filled"], s.get("limit"), s.get("scale", 10)
    last7 = [d["score"] for d in days[-7:] if d["score"] is not None]
    with_pain = sum(1 for x in last7 if x)
    summary = (f"Last 7 days: {with_pain} of {len(last7)} with a score above 0, highest {max(last7):g}/{scale}." if last7
               else "Nothing logged in the last 7 days.")
    desc = (f'{api.escape(s.get("what", ""))}. {summary}'
            + (f' Dashed line = {limit:g}/{scale}, the limit.' if limit is not None else "")
            + (f' Rule: {api.escape(s["rule"])}.' if s.get("rule") else ""))
    chart = {"cats": [{"key": d["date"], "label": date.fromisoformat(d["date"]).strftime("%-d %b") if i % 7 == 0 else "",
                       "title": date.fromisoformat(d["date"]).strftime("%a %-d %b")
                       + (" · not logged" if d.get("missing") else "") + (f' · {d["note"]}' if d.get("note") else "")}
                      for i, d in enumerate(days)],
             "series": [{"name": s.get("label", key), "color": "var(--s2)", "values": [d["score"] for d in days]}],
             "limit": limit, "scale": scale}
    return api.card(f"c-score-{key}", s.get("label", key), desc), chart


def recovery_scores(api):
    scores = load_scores(api)
    if not scores:
        return ""
    cards, data = [], {}
    for key, s in scores.items():
        html, chart = score_card(api, key, s)
        cards.append(html)
        data[key] = chart
    html = api.section("Daily scores", "Scores you log each day (data/scores.json): pain, soreness or anything else worth "
                                       "watching, against the limit you set for it.") + api.grid(*cards)
    script = r"""for(const [k,c] of Object.entries(DATA.scores)){const el=$('#c-score-'+k);if(!el)continue;
  barChart(el,{height:200,cats:c.cats,series:c.series,y:{fmt:'int',max:c.scale},
    hlines:c.limit==null?[]:[{y:c.limit,text:'limit'}]})}
"""
    return {"html": html, "data": {"scores": data}, "script": script}


SLOTS = {(PAGE, SLOT): recovery_scores}
