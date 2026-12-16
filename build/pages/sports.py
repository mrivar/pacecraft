"""history.html: the sports other than running. One tab per sport with enough sessions (SPORT_TAB_MIN), the rest in one
"Other" tab, and the table comparing every sport (in the Volume tab). Sessions come from strength.json → other_sports
(watch recordings and day logs) and activities.json (team sports' recordings, with the minutes played)."""

import re
import statistics as st
from collections import defaultdict
from datetime import date, timedelta
from html import escape

from config import DAY_LOG_SOURCE
from metrics import ATTEMPT_RISE, ATTEMPT_SMOOTH, DAY_LOG_SPORTS

from .common import section, GYM_APP, OTHER, OTHER_SPORTS, RUNS, STRENGTH, TEAM, UPDATED, activity_url, by_period, card, day, details, period_of, \
    period_start, slot, table

SPORT_TAB_MIN = 5  # sessions a sport needs for a tab of its own; the others share "Other"
LATEST = 15        # sessions listed before the rest fold


def sport_label(sp):
    """What the pages call a sport: a team sport's label (config.json → sports.load), else its name."""
    return TEAM[sp]["label"] if sp in TEAM else sp.replace("_", " ").capitalize()


def sport_key(sp):
    """The sport's tab: history.html#<key>."""
    return re.sub(r"[^a-z0-9]+", "-", sp.lower()).strip("-")


def sport_sessions():
    """{sport: sessions oldest first}, each {date, name, minutes, avg_hr, id, attempts, match}: match = the team-sport recording
    (activities.json) with its HR trace and minutes played, attempts = a climbing recording's attempts."""
    out = defaultdict(list)
    for a in OTHER_SPORTS:
        out[a["sport"]].append({"date": a["date"], "name": a.get("name") or "", "minutes": a.get("minutes"), "avg_hr": a.get("avg_hr"),
                                "id": a.get("strava_id"), "attempts": a.get("attempts"), "match": None})
    for a in OTHER:
        if a["sport"] in TEAM:
            out[a["sport"]].append({"date": a["start_local"][:10], "name": TEAM[a["sport"]]["label"],
                                    "minutes": round(a["duration"] / 60) if a.get("duration") else None, "avg_hr": a.get("avg_hr"),
                                    "id": a.get("strava_id"), "attempts": None, "match": a})
    return {sp: sorted(v, key=lambda x: x["date"]) for sp, v in out.items()}


def sports_order(sessions):
    """Sports by sessions in the last 12 months, then in all."""
    year_ago = (date.fromisoformat(UPDATED) - timedelta(days=365)).isoformat()
    return sorted(sessions, key=lambda sp: (-sum(1 for x in sessions[sp] if x["date"] >= year_ago), -len(sessions[sp]), sp))


def _when(x, year=True):
    return date.fromisoformat(x["date"]).strftime("%a %-d %b" + (" %Y" if year else ""))


def _name(x):
    return escape(re.sub(r"^[^\w(]+", "", x["name"] or "")) or "–"


def _sv(x):
    url = activity_url(x["id"])
    return f' <a class="sv" href="{url}" target="_blank" rel="noopener">↗</a>' if url else ""


def period_table(sp, xs, end):
    """Per season or year: sessions, per week, weeks with one, hours (when every session has a duration), with watch HR, longest gap."""
    first = date.fromisoformat(xs[0]["date"])
    mon = lambda d: d - timedelta(days=d.weekday())

    def rows(mode):
        by = defaultdict(list)
        for x in xs:
            by[period_of(date.fromisoformat(x["date"]), mode)].append(x)
        out = []
        for k in sorted(by):
            ys, p0 = by[k], period_start(k, mode)
            s0 = max(p0, first)
            p_end = min(p0.replace(year=p0.year + 1) - timedelta(days=1), end)
            n_weeks = max((p_end - s0).days + 1, 7) / 7
            ds = sorted({date.fromisoformat(y["date"]) for y in ys})
            longest = max([(b - a).days for a, b in zip(ds, ds[1:])] + [(p_end - ds[-1]).days])
            hours = f'{sum(y["minutes"] for y in ys) / 60:.0f}' if all(y["minutes"] is not None for y in ys) else "–"
            out.append([k + (" (from " + s0.strftime("%-d %b") + ")" if s0 > p0 else "") + (" so far" if p_end == end else ""),
                        str(len(ys)), f"{len(ys) / n_weeks:.1f}", f"{min(len({mon(d) for d in ds}) / n_weeks, 1) * 100:.0f}%", hours,
                        str(sum(1 for y in ys if y["avg_hr"])), str(longest)])
        head = [mode.capitalize(), "Sessions", "Per week", "Weeks with a session", "Hours", "With watch HR", "Longest gap (days)"]
        keep = [i for i in range(len(head)) if not (i in (4, 5) and all(r[i] in ("–", "0") for r in out))]  # columns with nothing in them go
        return table([head[i] for i in keep], [[r[i] for i in keep] for r in out], num_cols=range(1, len(keep)))
    logged = (f' Session days from {DAY_LOG_SOURCE} (one log per day) plus the watch, which recorded only some: hours only when every '
              "session of the period was recorded.") if sp in DAY_LOG_SPORTS else ""
    return (f'<div class="card"><h3>Per {by_period(lambda m: m, "span")}</h3><p class="desc">Per week counts every week of the period up to today '
            f'(from the first session, {first.strftime("%-d %b %Y")}).{logged}</p>\n{by_period(rows)}</div>')


def team_section(sp, xs):
    """A team sport's matches (config.json → sports.load with play_hr): HR with the minutes played shaded, and a table. (html, data)."""
    t = TEAM[sp]
    matches = [x["match"] for x in xs if x["match"] and x["match"].get("hr10")][::-1]
    if not matches or not t["play_hr"]:  # no on-court threshold: nothing to shade
        return "", None

    def rec(a):  # seconds the watch was recording (the 10 s HR trace has None in pauses)
        return sum(10 for h in a["hr10"] if h)
    foot = []
    for a in matches:
        def state(tt, a=a):
            return "on court" if any(p0 <= tt < p1 for p0, p1 in a["play"]) else "bench"
        foot.append({"label": date.fromisoformat(a["start_local"][:10]).strftime("%a %-d %b"),
                     "bands": [{"x0": p0 / 60, "x1": p1 / 60} for p0, p1 in a["play"]],
                     "points": [{"x": i / 6, "y": h, "title": f"{i // 6}:{i % 6}0 · {state(i * 10)}"} for i, h in enumerate(a["hr10"]) if h]})
    rows = [[date.fromisoformat(a["start_local"][:10]).strftime("%a %-d %b %Y"),
             f'{rec(a) / 60:.0f}\'' + (f' <span class="small">of {a["duration"] / 60:.0f}\'</span>' if a["duration"] - rec(a) > 120 else ""),
             f'{a["played"] / 60:.0f}\'', f'{len(a["play"])}', f'{a["avg_hr"]:.0f}', str((a.get("coros") or {}).get("load") or "–")] for a in matches]
    html = (card(f"c-team-{sport_key(sp)}", "Match by match", f"Heart rate from the watch; shaded = on court. A stretch counts as played when the 30-second median HR is {t['play_hr']}+ bpm "
                 f"(on court HR stays high, on the bench it falls within a couple of minutes); bench breaks under {t['play_min_s']} s count as play and play bursts under {t['play_min_s']} s (warm-up) don't. "
                 "HR falls more slowly than it rises, so each shift reads about half a minute long. Gaps in the line = the recording was paused. Hover for the minute; pick a match above the chart.")
            + f'''\n<div class="card"><h3>Every match</h3><p class="desc">Recorded = time the watch was recording (when it was paused, "of" gives start to end); shifts = stretches on court. COROS load is the watch's own figure. {escape(t["label"])} counts in the <a href="load.html#load-balance">load balance</a> next to the runs.</p>
{table(["Date", "Recorded", "Played", "Shifts", "Avg HR", "COROS load"], rows, num_cols=range(1, 6))}</div>\n''')
    return html, {"matches": foot, "playHr": t["play_hr"]}


def attempts_section(sp, xs, end):
    """Recordings with attempts read from the heart rate (climbing): session by session, and a table. (html, data)."""
    rec = [x for x in xs if x["attempts"]][::-1]
    if not rec:
        return "", None
    att = []  # one session at a time: HR with each attempt shaded (rise start → peak), like a team sport's match chart
    for x in rec:
        a = x["attempts"]
        if not a.get("hr10"):
            continue
        spans = a["spans"]

        def c_state(t, spans=spans):
            k = next((j for j, (r0, r1) in enumerate(spans) if r0 <= t <= r1 + 10), None)
            return "rest" if k is None else f"attempt {k + 1}"
        nm = re.sub(r"^Bouldering at |^Bouldering$", "", re.sub(r"^[^\w(]+", "", x["name"] or ""))
        d_ = date.fromisoformat(x["date"])  # the picker spans seasons: the year when it isn't this one
        att.append({"label": d_.strftime("%a %-d %b" + (" %Y" if d_.year != end.year else "")) + (" · " + nm if nm else ""),
                    "bands": [{"x0": r0 / 60, "x1": r1 / 60} for r0, r1 in spans],
                    "points": [{"x": i / 6, "y": h, "title": f"{i // 6}:{i % 6}0 · {c_state(i * 10)}"} for i, h in enumerate(a["hr10"]) if h]})
    rows = [[_when(x), _name(x), str(x["minutes"]), str(x["avg_hr"] or "–"), str(x["attempts"]["attempts"]), f'{x["attempts"]["per_hour"]:.0f}',
             str(x["attempts"]["peak"]), str(x["attempts"]["max"]),
             f'{x["attempts"]["rest"] // 60}:{x["attempts"]["rest"] % 60:02d}' if x["attempts"]["rest"] else "–"] for x in rec]
    k = sport_key(sp)
    html = ((card(f"c-att-{k}", "Session by session", f"Heart rate from the watch (running median over {2 * ATTEMPT_SMOOTH + 1} s); shaded = an attempt, from where HR leaves the low to its peak "
                  f"(a rise of {ATTEMPT_RISE}+ bpm, see Attempts per session below). HR peaks just after you come off the wall, so each band ends a few seconds late; "
                  "a short easy problem that barely moves HR isn't counted. Gaps in the line = the recording was paused. Hover for the minute; pick a session above the chart.") if att else "")
            + f'''<div class="card"><h3>Attempts per session</h3><p class="desc">Sessions recorded on the watch, from the heart rate: each rise of {ATTEMPT_RISE}+ bpm from the last low is an attempt
(bouldering: 20–60 s on the wall, HR peaks just after). Avg HR is the whole session, rests included; the median peak is how hard the attempts were.
Between = median time from one attempt's peak to the next.</p>
{table(["Date", "Session", "Min", "Avg HR", "Attempts", "Per hour", "Median peak", "Max HR", "Between"], rows, num_cols=range(2, 9))}</div>''')
    return html, att


def sessions_table(xs, sport_col=False):
    """Newest first: the latest LATEST, the rest folded."""
    head = ["Date", *(["Sport"] if sport_col else []), "Session", "Min", "Avg HR"]
    rows = [[_when(x) + _sv(x), *([escape(sport_label(x["sport"]))] if sport_col else []), _name(x),
             str(x["minutes"]) if x["minutes"] is not None else "–", f'{x["avg_hr"]:.0f}' if x["avg_hr"] else "–"] for x in xs[::-1]]
    n = len(head)
    return (table(head, rows[:LATEST], num_cols=range(n - 2, n))
            + (details(f"All {len(rows)} sessions", table(head, rows[LATEST:], num_cols=range(n - 2, n))) if len(rows) > LATEST else ""))


def all_sports_table():
    """Volume tab: every sport side by side, running and the gym included: sessions · hours per season or year, median avg HR."""
    rows_by = defaultdict(lambda: defaultdict(list))
    for r in RUNS:
        rows_by["Running"][day(r)].append({"minutes": (r.get("moving_time") or 0) / 60, "avg_hr": r.get("avg_hr")})
    for x in STRENGTH:  # the gym: its app's minutes, the watch's HR when it recorded the session
        rows_by["Gym"][date.fromisoformat(x["date"])].append({"minutes": x["minutes"], "avg_hr": (x.get("hr") or {}).get("avg")})
    for sp, xs in sport_sessions().items():
        for x in xs:
            rows_by[sport_label(sp)][date.fromisoformat(x["date"])].append(x)
    if len(rows_by) < 2:  # only one sport: the rest of the page already says it all
        return ""

    def cell(xs):  # hours only when every session has a duration (days from a log don't)
        if not xs:
            return "–"
        return str(len(xs)) + (f' · {sum(a["minutes"] for a in xs) / 60:.0f} h' if all(a["minutes"] is not None for a in xs) else "")

    def tab(mode):
        by = {sp: defaultdict(list) for sp in rows_by}
        for sp, days in rows_by.items():
            for d, xs in days.items():
                by[sp][period_of(d, mode)] += xs
        keys = sorted({k for v in by.values() for k in v})
        flat = lambda sp: [a for v in by[sp].values() for a in v]
        rows = [[escape(sp)] + [cell(by[sp][k]) for k in keys]
                + [f'{st.median(a["avg_hr"] for a in flat(sp) if a["avg_hr"]):.0f}' if any(a["avg_hr"] for a in flat(sp)) else "–"]
                for sp in sorted(by, key=lambda s: -len(flat(s)))]
        return table(["Sport"] + keys + ["Median avg HR"], rows, num_cols=range(1, len(keys) + 2))
    gym = f" The gym row is every {GYM_APP} session, hours from {GYM_APP}, HR only from the watch-recorded ones." if STRENGTH else ""
    return (f'<h2 id="all-sports">All sports</h2><div class="card"><h3>Sessions · hours per {by_period(lambda m: m, "span")}</h3>'
            f'<p class="desc">Every sport side by side, and the median of each session\'s average HR.{gym}{slot("history.html", "all-sports-desc")}</p>\n'
            f'{by_period(tab)}</div>')


def sport_tabs():
    """The tabs after Volume, Shoes and Analyses: [(key, label, html)], their DATA and script."""
    end = date.fromisoformat(UPDATED)
    sessions = sport_sessions()
    order = sports_order(sessions)
    own = [sp for sp in order if len(sessions[sp]) >= SPORT_TAB_MIN]
    rest = [sp for sp in order if sp not in own]
    tabs, team, att = [], {}, {}
    for sp in own:
        xs = sessions[sp]
        k = sport_key(sp)
        t_html, t_data = team_section(sp, xs) if sp in TEAM else ("", None)
        a_html, a_data = attempts_section(sp, xs, end)
        if t_data:
            team[k] = t_data
        if a_data:
            att[k] = a_data
        html = (f'<h2 id="{k}-sessions">{escape(sport_label(sp))}</h2>\n<p class="sub">{len(xs)} sessions since '
                f'{date.fromisoformat(xs[0]["date"]).strftime("%-d %b %Y")}, the last on {_when(xs[-1])}.</p>\n'
                + period_table(sp, xs, end) + "\n" + t_html + a_html
                + f'\n<div class="card"><h3>Sessions</h3><p class="desc">Newest first; ↗ opens the activity.</p>{sessions_table(xs)}</div>')
        tabs.append((k, escape(sport_label(sp)), html))
    section("history.html", "", att, tag="attempts")  # no attempts read anywhere: their Sources line goes
    if rest:
        xs = sorted(({**x, "sport": sp} for sp in rest for x in sessions[sp]), key=lambda x: x["date"])
        names = ", ".join(f"{sport_label(sp).lower()} ({len(sessions[sp])})" for sp in rest)
        tabs.append(("other-sports", "Other", f'<h2 id="other-sessions">Other sports</h2>\n<p class="sub">Sports with fewer than {SPORT_TAB_MIN} sessions: '
                     f'{escape(names)}. Each gets its own tab from its {SPORT_TAB_MIN}th.</p>\n<div class="card">{sessions_table(xs, sport_col=True)}</div>'))
    script = r"""
// a team sport's matches and a climbing tab's sessions: one chart each, with its own picker
for(const [k,T] of Object.entries(DATA.team||{})){const box=$('#c-team-'+k);if(!box||!T.matches.length)continue;
  const draw=i=>{const F=T.matches[i];fresh(box,h=>lineChart(h,{height:260,x:{type:'num',fmt:'int',title:'min'},y:{fmt:'bpm',title:'bpm'},
    bands:F.bands,hlines:[{y:T.playHr,text:'on court ≥ '+T.playHr}],series:[{name:'HR',color:'var(--s6)',points:F.points,width:1.5,gap:0.5}],legend:false,crosshair:true}))};
  toggle(box,T.matches.map((f,i)=>({label:f.label,value:i,on:i===0})),draw);box.previousElementSibling.classList.add('wrap');draw(0)}
for(const [k,A] of Object.entries(DATA.attempts||{})){const box=$('#c-att-'+k);if(!box||!A.length)continue;
  const draw=i=>{const C=A[i];fresh(box,h=>lineChart(h,{height:260,x:{type:'num',fmt:'int',title:'min'},y:{fmt:'bpm',title:'bpm'},
    bands:C.bands,series:[{name:'HR',color:'var(--s6)',points:C.points,width:1.5,gap:0.5}],legend:false,crosshair:true}))};
  toggle(box,A.map((c,i)=>({label:c.label,value:i,on:i===0})),draw);box.previousElementSibling.classList.add('wrap');draw(0)}
""" if team or att else ""
    return tabs, {"team": team, "attempts": att}, script
