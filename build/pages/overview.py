"""index.html: the overview: this week, readiness, load mix, latest review, month calendar."""

import json
import re
import statistics as st
from collections import defaultdict
from datetime import date, timedelta
from html import escape

from config import CALENDAR_SPORTS, CAL_FROM, CFG, EASY_SHARE, LT1, MODULES, SEASON_START, SHORT_NIGHT_H
from config import REF_HR
import template
from .common import CHECKPOINTS, LEFT_OUT_WHY, shown, NO_HR_SHORT, activity_url, RECENT, RECENT_TXT, DATA, DAYS, DAY_NAMES, DIST_U, HAS_HR, TEAM, team_txt, HEALTH, OTHER, OTHER_SPORTS, PACE_U, PHASES, PLAN, RACES_DOC, REVIEWS, RUNS, RUNS_PLUS, STRENGTH, TODAY, UPDATED, V150_AIM, V150_BY, box, card, day, dist_txt, fdate, ms, pace, page, period_of, period_start, rolling_median, v150_cls, v150_hlines, v150_now, v150_point, v150_points, v150_trailing, v150_weekly, weekly_km, win_panes, win_toggle
from .load import BUCKETS, LB_PANES, NEAR_TXT, OFF, mix_bars, mix_cls, mix_txt
from .no_runs import ARCHIVE_WAITING, GYM_ONLY, next_run, no_runs_box, pace_waits_for, waiting_tile
from .races import race_plan_box
from .strength import focus_label
from .gym import routine_link, routine_of
from .weeks import RACE_RUNS, RUN_SESSIONS, day_done, gym_planned, gym_week, plan_week, run_spikes, spike_txt, spike_week_txt, week_days
from .reviews import easy_runs
from .plan import TYPE_LABEL, WEEK_LABELS, _Labels, chip, race_link, team_open, week_note


def week_grid(w, today):
    """A plan week as day cards, with what was actually done (runs, team sports) under each day. A session counts as missed only
    up to the last day with data."""
    s0 = date.fromisoformat(w["start"])
    days = week_days(w)
    out = '<div class="wk">'
    for i, (d, name) in enumerate(zip(DAYS, DAY_NAMES)):
        dd = s0 + timedelta(days=i)
        planned = [x for x in days[d] if x["t"] != "rest"]
        cell = "".join(chip(x) for x in planned) or '<span class="chip rest">Rest or upper body</span>'
        cell += day_done(dd, planned, min(today, date.fromisoformat(UPDATED))) + race_link(dd)
        out += f'<div class="d{" today" if dd == today else ""}"><div class="dn">{name} {dd.day}</div>{cell}</div>'
    return out + "</div>"


def week_block(label, w, today, grid=True):
    """A plan week as on the overview: heading (phase, km, easier/peak week, team-sport swap), the day cards, the note and race plans.
    grid=False leaves the day cards out (the calendar's week details)."""
    s0 = date.fromisoformat(w["start"])
    # team sports the week can still take but doesn't have yet: how to swap (same rule as the "or <sport>" pill on plan.html)
    fb = ""
    for sp in TEAM:
        if any(x["t"] == sp for d in DAYS for x in w["days"].get(d, []) if x) or \
                not any(team_open(w, sp, s0 + timedelta(days=i), today) for i in range(7)):
            continue
        lab = TEAM[sp]["label"].lower()
        sw = PLAN.get("swaps", {}).get(sp, {}).get("week", {})  # plan.json → swaps → <sport>: how a week takes it
        swap = sw.get(PHASES.get(w["phase"]).swap_key, f"{lab} instead of one run")
        tpl = next((t["id"] for t in (PLAN.get("templates") or {}).get("weeks", []) if t.get("key") == sp and t.get("id")), None)
        fb += f' · {lab} this week? ' + (f'Swap as in the <a href="plan.html#{tpl}">{lab} template</a>: {swap}' if tpl else f"Swap: {swap}")
    done = sum((r.get("distance") or 0) for r in RUNS if s0 <= day(r) < s0 + timedelta(days=7)) / 1000
    km = f"{dist_txt(done, ".0f", False)} / {dist_txt(w['km'], "g")}" if s0 <= today else f"{dist_txt(w['km'], "g")} planned"
    races_in = "".join(race_plan_box(g) for g in RACES_DOC["goals"]
                       if g.get("plan") and s0 <= date.fromisoformat(g["date"]) < s0 + timedelta(days=7))
    now = s0 <= today < s0 + timedelta(days=7)
    return (f'<div class="wkblock{" now" if now and grid else ""}"><h4>{label} · {s0.strftime("%-d %b")}'
            f' <span class="small">{PHASES.get(w["phase"]).name} · {km}{" · easier week" if w["deload"] else ""}{" · " + WEEK_LABELS[w["label"]] + " week" if w.get("label") else ""}{fb}</span></h4>'
            + (week_grid(w, today) if grid else "") + (f'<div class="small wknote">{week_note(w)}</div>' if w["note"] else "")
            + (f'<p class="small">{sp}</p>' if (sp := spike_week_txt(s0)) else "") + races_in + "</div>")


# ── month calendar (overview): plan weeks as rows, compact day cells, details of a day or week on click
CAL_AB = _Labels({"easy": "E", "long": "L", "quality": "Q", "race": "R", "legs": "Lg", "gym": "Gy", "upper": "Up", "run": "Run",
                  **{n: t["abbr"] for n, t in TEAM.items()},  # team sports (config.json → sports.load → abbr)
                  **{f"other {sp}": ab for sp, ab in CALENDAR_SPORTS.items()}})  # other sports (config.json → sports.calendar): class "ci other <sport>"


def readiness_day(dd):
    """The overview's readiness rule on one morning: (good/warn/bad, tooltip), or None without HRV that day.
    Red: HRV below range today and yesterday, or resting HR 5+ over the previous 7 days' mean.
    Amber: HRV below range today, its 7-day average below today's range (HRV_AVG_DAYS, at least HRV_AVG_MIN nights),
    resting HR 3+ over, or a night under SHORT_NIGHT_H. A low night followed by a recovered one is not amber on its own.
    Why these HRV rules: docs/metrics.md → Readiness."""
    hd = {d["date"]: d for d in HEALTH["days"]}
    x = hd.get(dd.isoformat())
    if not x or not x.get("hrv"):
        return None
    prev_hrv = hd.get((dd - timedelta(days=1)).isoformat(), {})
    below = lambda d: bool(d.get("hrv") and d.get("hrv_lo") is not None and d["hrv"] < d["hrv_lo"])  # no range yet: not below
    low_n = below(x) + below(prev_hrv)
    week = [hd[k]["hrv"] for k in ((dd - timedelta(days=i)).isoformat() for i in range(HRV_AVG_DAYS)) if hd.get(k, {}).get("hrv")]
    avg = st.mean(week) if len(week) >= HRV_AVG_MIN else None
    avg_low = avg is not None and x.get("hrv_lo") is not None and avg < x["hrv_lo"]
    prev = [hd[k]["rhr"] for k in ((dd - timedelta(days=i)).isoformat() for i in range(1, 8)) if hd.get(k, {}).get("rhr")]
    rhr_up = x.get("rhr", 0) - st.mean(prev) if prev and x.get("rhr") else 0
    short = bool(x.get("sleep_min")) and x["sleep_min"] < SHORT_NIGHT_H * 60
    cls = "bad" if low_n == 2 or rhr_up >= 5 else "warn" if below(x) or avg_low or rhr_up >= 3 or short else "good"
    sleep = f' · sleep {x["sleep_min"] / 60:.1f} h' + (" (short night)" if short else "") if x.get("sleep_min") else ""
    rng = f' (range {x["hrv_lo"]}–{x["hrv_hi"]})' if x.get("hrv_lo") is not None else ""
    wk = f' · 7-day avg {avg:.0f} ms' + (" (below range)" if avg_low else "") if avg is not None else ""
    return cls, f'Readiness: HRV {x["hrv"]} ms{rng}{wk} · resting HR {x.get("rhr", "–")}{sleep}'


HRV_AVG_DAYS, HRV_AVG_MIN = 7, 3  # the rolling HRV average of readiness_day: 7 days (Plews et al.), and at least 3 nights in them (their minimum per week)


HARD_RUNS = ("long", "tempo", "intervals", "race")  # run types (metrics.py) flagged when done on an amber/red readiness morning


def race_day_note(x, dd):
    """A planned race whose day km is longer than the race (warm-up and cool-down): say so in its text."""
    g = next((g for g in RACES_DOC["goals"] if g["date"] == dd.isoformat()), None) if x["t"] == "race" else None
    if g and x.get("km") and x["km"] > g["distance_km"] + .5:
        return {**x, "txt": x["txt"] + f' · ~{dist_txt(x["km"], "g")} on the day with warm-up and cool-down'}
    return x


def day_items(dd, planned, today, ready=None):
    """A day's entries [(type, label, state, title, line, url, routine)]: url = the activity on Strava (None when unknown); routine = the
    key of the routine a gym session follows (plan.html → Gym), else None; label for the cell, title for its tooltip, line for the day's details
    (None while still to come); state done / miss / todo (still to come) / moved (legs done another day) / extra (done, not planned).
    `ready` is that morning's readiness (good / warn / bad): a hard run (HARD_RUNS) on a warn or bad morning gets state + "-hot"
    and a note, since the plan's readiness rule says to swap it for an easy run.
    Planned runs are matched in order with the day's runs; leg sessions follow day_done's rule (missed only once the week is over)."""
    runs = [r for r in RUNS if day(r) == dd]
    team = [a for a in OTHER if date.fromisoformat(a["start_local"][:10]) == dd and a["sport"] in TEAM]
    gym = [x for x in STRENGTH if x["date"] == dd.isoformat()]
    legs_done = [x for x in gym if x["leg"]]
    past = dd < today
    # leg sessions count anywhere in their week (as in day_done): the week's planned ones are matched in order with Hevy's
    monday = dd - timedelta(days=dd.weekday())
    w = plan_week(monday)
    before = sum(1 for d in DAYS[:dd.weekday()] for x in week_days(w)[d] if x["t"] == "legs") if w else 0
    n_week = sum(1 for x in STRENGTH if x["leg"] and monday.isoformat() <= x["date"] <= (monday + timedelta(days=6)).isoformat())
    week_over = monday + timedelta(days=6) < today
    km_ = lambda r: (r.get("distance") or 0) / 1000
    # run time for the details: whole minutes of moving time, as the plan writes sessions (45'); races: elapsed h:mm:ss (closer to the official time)
    dur_ = lambda r, k="moving_time": "" if not r.get(k) else (lambda t: f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}")(int(r[k])) + " · " if k == "elapsed_time" else f"{round(r[k] / 60)}' · "
    hr_ = lambda r: f'{r["hr_med"]} bpm' if r.get("hr_med") else "no HR"
    spike = lambda r: f" · {spike_txt(*run_spikes()[r['id']])}" if r["id"] in run_spikes() else ""  # Frandsen et al. 2025
    run_line = lambda lab, r: f'{lab} · {r.get("name") or "Run"} · {dist_txt(km_(r), ".1f")} · {dur_(r)}{hr_(r)}{spike(r)}'
    sv = activity_url  # imported files: no page
    gym_url = lambda x: sv((x.get("hr") or {}).get("strava_id"))
    leg_line = lambda lab, x: f'{focus_label(x) if x.get("parts") else lab} · {x["title"]} · {x["leg_sets"]} leg sets, {x["minutes"]}\''
    out, ri, li, k = [], 0, 0, 0
    used = []  # gym sessions already matched to a planned one (leg or strength-plan session): not extras
    g_before, g_week = gym_week(dd)
    gk = 0
    flag = {"warn": "amber", "bad": "red"}.get(ready)
    def hot(r, item):  # mark a hard run done on an off morning
        if not flag or r.get("type") not in HARD_RUNS:
            return item
        t, lab, st_, tt, line, url = item
        note = f" · hard run on {'an amber' if flag == 'amber' else 'a red'} readiness morning"
        return t, lab, st_ + " hot", tt + note, line + note, url
    for x in planned:
        t = x["t"]
        if t in RUN_SESSIONS:
            lab = f'{TYPE_LABEL[t]} {dist_txt(x["km"], "g", False)}' if x.get("km") else TYPE_LABEL[t]
            # a race day's plan km includes warm-up and cool-down: label it by the race's own distance (races.json, "10K …")
            g = next((g for g in RACES_DOC["goals"] if g["date"] == dd.isoformat()), None) if t == "race" else None
            if g:
                lab = "Race " + g["race"].split()[0]
            if ri < len(runs):
                r = runs[ri]
                ri += 1
                out.append(hot(r, (t, f'{TYPE_LABEL[t]} {km_(r):.1f}', "done", f'{run_line(TYPE_LABEL[t], r)} (planned: {x["txt"]})', run_line(TYPE_LABEL[t], r), sv(r["id"]))))
            else:
                out.append((t, lab, "miss" if past else "todo", x["txt"], f"{TYPE_LABEL[t]} · not run" if past else None, None))
        elif t in TEAM:
            a0 = next((a for a in team if a["sport"] == t), None)
            lab = TEAM[t]["label"]
            st_ = "done" if a0 else "miss" if past else "todo"
            mins = f" {a0['played'] / 60:.0f}'" if a0 and a0.get("played") else ""
            line = (f"{lab} · {a0['played'] / 60:.0f}' played of {a0['duration'] / 60:.0f}' recorded" if a0 and a0.get("played")
                    else lab if a0 else f"No {lab.lower()}" if past else None)
            out.append((t, lab + mins, st_, x["txt"], line, sv(a0.get("strava_id")) if a0 else None))
            if a0:
                team.remove(a0)
        elif t == "legs":
            ab = "Legs A+B" if x["txt"].startswith("A + B") else "Legs A" if x["txt"].startswith("A") else "Legs B"
            tt, line, url = x["txt"], None, None
            while li < len(legs_done) and any(legs_done[li] is u for u in used):
                li += 1
            if li < len(legs_done):
                used.append(legs_done[li])
                st_, line, url = "done", leg_line(ab, legs_done[li]), gym_url(legs_done[li])
                tt = f"{line} (planned: {tt})"
                ab = legs_done[li].get("parts") or ab  # legs inside a mixed workout: "Legs B + Back"
                li += 1
            elif before + k < n_week:
                st_, line, tt = "moved", f"{ab} · done another day this week", tt + " → done another day this week"
                ab += " ↷"
            else:
                st_ = "miss" if week_over else "todo"
                line = f"{ab} · no leg session this week" if week_over else None
            k += 1
            out.append(("legs", ab, st_, tt, line, url, routine_of(session=legs_done[li - 1]) if st_ == "done" else routine_of(x.get("variant"))))
        elif t == "gym":  # a strength-plan session: any gym session that day does it; else one done another day this week
            ab, tt, line, url = x["txt"].split(" · ")[0], x["txt"], None, None
            g0 = next((g for g in gym if not any(g is u for u in used)), None)
            if g0:
                used.append(g0)
                st_, url = "done", gym_url(g0)
                line = f'{focus_label(g0)} · {g0["title"]} · {g0["sets"]} sets' + (f', {g0["leg_sets"]} for the legs' if g0["leg"] else "") + f', {g0["minutes"]}\''
                tt = f"{line} (planned: {tt})"
            elif g_before + gk < g_week:
                st_, line, tt = "moved", f"{ab} · done another day this week", tt + " → done another day this week"
                ab += " ↷"
            else:
                st_ = "miss" if week_over else "todo"
                line = f"{ab} · no gym session this week" if week_over else None
            gk += 1
            out.append(("gym", ab, st_, tt, line, url, x["routine"]))
    for r in runs[ri:]:
        if (rc := RACE_RUNS.get(r["id"])):  # a past race: "Race 10K", with the official time
            line = f'Race · {r.get("name") or "Race"}' + (f' · official {rc["official_time"]}' if rc.get("official_time") and rc["official_time"] not in (r.get("name") or "") else "") + f' · {dist_txt(km_(r), ".1f")} · {dur_(r, "elapsed_time")}{hr_(r)}'
            out.append(("race", f'Race {rc["label_km"]:g}K', "extra", line, line, sv(r["id"])))
        else:
            out.append(hot(r, ("run", f'Run {km_(r):.1f}', "extra", run_line("Run", r), run_line("Run", r), sv(r["id"]))))
    for a in team:  # unplanned team-sport sessions
        lab = TEAM[a["sport"]]["label"]
        line = f"{lab} · {a['played'] / 60:.0f}' played" if a.get("played") else lab
        out.append((a["sport"], lab, "extra", line, line, sv(a.get("strava_id"))))
    for x in [x for x in legs_done[li:] if not any(x is u for u in used)]:  # an unplanned leg day: its variant from the Hevy title ("Leg A · Light", "Leg Day A+B • Light")
        v = re.search(r"\bLegs?(?: Day)? (A ?\+ ?B|A|B)\b", x["title"])
        ab = x.get("parts") or (f'Legs {v.group(1).replace(" ", "")}' if v else "Legs")
        out.append(("legs", ab, "extra", leg_line(ab, x), leg_line(ab, x), gym_url(x), routine_of(session=x)))
    for x in gym:
        if not x["leg"] and not any(x is u for u in used):
            line = f'{focus_label(x)} · {x["title"]} · {x["sets"]} sets, {x["minutes"]}\''
            out.append(("upper", x.get("parts") or line.split(" · ")[0], "extra", line, line, gym_url(x), routine_of(session=x)))
    for a in OTHER_SPORTS:
        if a["sport"] in CALENDAR_SPORTS and a["date"] == dd.isoformat():
            sp = a["sport"].capitalize()
            line = f"{sp} · " + (a.get("name") or sp) + (f' · {a["minutes"]}\'' if a.get("minutes") else "")
            out.append((f'other {a["sport"]}', sp, "extra", line, line, sv(a.get("strava_id"))))
    return [o + (None,) * (7 - len(o)) for o in out]  # the 7th: the routine a gym session follows (plan.html → Gym), else None


def goal_race_items(dd, day_plan):
    """A goal race (races.json → goals) on a day whose plan has no race (not written into the plan yet, or after its end):
    a planned race entry, so it shows on the calendar like the ones in the plan."""
    if any(x["t"] == "race" for x in day_plan):
        return []
    return [{"t": "race", "txt": f'RACE · {g["race"]}' + (f' · target {g["target"]}' if g.get("target") and g["target"] != "to decide" else "") + " · not in the plan yet",
             **({"km": g["distance_km"]} if g.get("distance_km") else {})}
            for g in RACES_DOC["goals"] if g["date"] == dd.isoformat()]


def month_calendar(months, today):
    """Month views (first day of each month in `months`), one shown at a time with ‹ › to move: rows are plan weeks (Mon–Sun)
    with a week column, day cells show short planned/done entries; clicking a day or a week shows its details below the grid."""
    panes = []
    for m0 in months:
        m1 = (m0 + timedelta(days=32)).replace(day=1)
        start = m0 - timedelta(days=m0.weekday())
        grid = '<div class="cal-g">' + "".join(f'<div class="cal-h">{n}</div>' for n in DAY_NAMES) + '<div class="cal-h cal-wh">Week</div>'
        details = ""
        wk = start
        while wk < m1:
            w = plan_week(wk)
            days = week_days(w) if w else {d: [] for d in DAYS}
            for i, d in enumerate(DAYS):
                dd = wk + timedelta(days=i)
                planned = [race_day_note(x, dd) for x in days[d] if x["t"] != "rest"] + goal_race_items(dd, days[d])
                rd = readiness_day(dd) if dd <= today else None
                items = day_items(dd, planned, today, rd and rd[0])
                states = {x[2].split()[0] for x in items}
                tint = ("" if not planned else
                        " ok" if dd <= today and states <= {"done", "extra", "moved"} else  # today too, once everything planned is done
                        " part" if dd < today and "miss" in states and states & {"done", "extra"} else
                        " no" if dd < today and "miss" in states else "")
                # only off mornings get a dot; good ones show their numbers in the day's details
                dot = f'<span class="rd {rd[0]}" title="{escape(rd[1])}"></span>' if rd and rd[0] != "good" else ""
                race = '<span class="cal-race" title="Race">🏁</span>' if any(x["date"] == dd.isoformat() for x in RACES_DOC["goals"] + RACES_DOC["races"]) else ""
                lines = "".join(f'<span class="ci {t}{" team" if t in TEAM else ""} {s_}" title="{escape(tt)}"><b>{CAL_AB[t]}</b><i>{escape(lab)}</i></span>' for t, lab, s_, tt, *_ in items)
                cls = ("cal-d" + (" out" if not (m0 <= dd < m1) else "") + (" today" if dd == today else "") + (" past" if dd < today else "") + tint)
                grid += (f'<button type="button" class="{cls}" data-k="{dd.isoformat()}"><span class="dn">{dd.day}{race}{dot}</span>{lines}</button>')
                # details: the overview's day card, plus gym, climbing and readiness
                card = "".join(chip(x) for x in planned) or ('<span class="chip rest">Rest or upper body</span>' if w else "")
                # what was done, one line each in the same form: what · name · numbers
                card += "".join(f'<span class="{"miss" if s_ == "miss" else "done" if s_.split()[0] in ("done", "extra") else "mv"}{" hot" if "hot" in s_ else ""}">{escape(line)}{f' <a class="sv" href="{url}" target="_blank" rel="noopener">Strava ↗</a>' if url else ""}{f" {routine_link(rk)}" if rk else ""}</span>'
                                for _, _, s_, _, line, url, rk in items if line) + race_link(dd)
                if rd:
                    card += f'<p class="small"><span class="st {rd[0]}">{escape(rd[1])}</span></p>'
                details += f'<div class="cal-x" data-k="{dd.isoformat()}" hidden><h4>{dd.strftime("%A %-d %B")}</h4><div class="wk1">{card}</div></div>'
            now = wk <= today < wk + timedelta(days=7)
            if w:
                done = sum((r.get("distance") or 0) for r in RUNS if wk <= day(r) < wk + timedelta(days=7)) / 1000
                km = f"{dist_txt(done, ".0f", False)}<small> / {dist_txt(w['km'], "g")}</small>" if wk <= today else f"<small>{dist_txt(w['km'], "g")}</small>"
                tags = " · ".join(t for t in (PHASES.get(w["phase"]).name, "easier" if w["deload"] else "", WEEK_LABELS.get(w.get("label") or "", "")) if t)
                grid += f'<button type="button" class="cal-w{" now" if now else ""}" data-k="w{wk.isoformat()}"><span class="km">{km}</span><span class="tg">{escape(tags)}</span></button>'
                details += f'<div class="cal-x" data-k="w{wk.isoformat()}" hidden>{week_block("Week", w, today, grid=False)}</div>'
            else:
                done = sum((r.get("distance") or 0) for r in RUNS if wk <= day(r) < wk + timedelta(days=7)) / 1000
                km = f'<span class="km">{dist_txt(done, ".0f", False)}<small> {DIST_U}</small></span>' if wk <= today and RUNS else ""
                grid += f'<div class="cal-w{" now" if now else ""}">{km}<span class="tg">no plan{" yet" if wk > max(today, date.today()) else ""}</span></div>'
            wk += timedelta(days=7)
        grid += "</div>"
        sel = today.isoformat() if m0 <= today < m1 else ""
        panes.append(f'<div class="calm" data-m="{m0.strftime("%Y-%m")}" data-title="{m0.strftime("%B %Y")}" data-sel="{sel}"'
                     f'{"" if m0 <= today < m1 else " hidden"}>{grid}<div class="cal-det">{details}</div></div>')
    return (f'<div class="cal" data-asof="{today.isoformat()}"><div class="cal-nav"><button type="button" class="cal-py" aria-label="A year back" title="A year back">«</button>'
            '<button type="button" class="cal-prev" aria-label="Previous month">‹</button>'
            '<b class="cal-t"></b><button type="button" class="cal-next" aria-label="Next month">›</button>'
            '<button type="button" class="cal-ny" aria-label="A year ahead" title="A year ahead">»</button>'
            '<button type="button" class="cal-today">Today</button></div><p class="small cal-stale" hidden></p>' + "".join(panes)
            + '<p class="small cal-key"><b>E</b> easy · <b>L</b> long · <b>Q</b> quality · <b>R</b> race · ' + "".join(f'<b>{t["abbr"]}</b> {t["label"].lower()} · ' for t in TEAM.values()) + '<b>Lg</b> legs · ' + ('<b>Gy</b> gym (the strength plan) · ' if gym_planned() else '') +
              '<b>Up</b> upper body' + "".join(f' · <b>{ab}</b> {sp}' for sp, ab in CALENDAR_SPORTS.items()) + '. Faded = planned, ✗ = missed, ↷ = ' + ('gym or leg' if gym_planned() else 'leg') + ' session done another day of the week. A green day = everything planned for it done (today too, as soon as it is), amber = part of it, red = none of it. A dot marks an amber or red readiness morning (red: HRV below range two mornings running or resting HR 5+ over its 7-day average; amber: HRV below range this morning or its 7-day average below range, resting HR 3+ over, or a night under 6 h); a hard run (long, tempo, intervals, race) on such a morning is underlined in that colour. Tap a day or a week for details; then the arrow keys move between days.</p></div>')


# month switching and day/week details for month_calendar.
# The today marker follows the browser's date (as on the German progress page): today outline, past fading, current week,
# opened month/day. When that date is past the last month built, the months up to it are added, empty. Tints, week km and readiness stay as of the data date (data-asof), and a note says so when it's older.
# Keyboard, once a day has focus (clicked or tabbed to): ← → a day, ↑ ↓ a week, Page Up / Down a month, Home / End the
# week's Monday / Sunday, Esc closes the details. The month follows the day; it stops at the calendar's first and last month.
CAL_JS = r"""
(function(){const cal=document.querySelector('.cal');if(!cal)return;
  const n=new Date(),LIVE=n.getFullYear()+'-'+String(n.getMonth()+1).padStart(2,'0')+'-'+String(n.getDate()).padStart(2,'0'),AS=cal.dataset.asof;
  const D=k=>new Date(k+'T00:00:00Z'),iso=d=>d.toISOString().slice(0,10),name=(k,o)=>D(k).toLocaleDateString('en-GB',{timeZone:'UTC',...o});
  const emptyMonth=m=>{const el=document.createElement('div');el.className='calm';el.dataset.m=m;el.dataset.title=name(m+'-01',{month:'long',year:'numeric'});el.hidden=true;
    let g=[...cal.querySelectorAll('.calm .cal-h')].slice(0,8).map(h=>h.outerHTML).join(''),x='';const d=D(m+'-01');d.setUTCDate(1-(d.getUTCDay()+6)%7);
    while(iso(d).slice(0,7)<=m){const mon=iso(d);
      for(let j=0;j<7;j++,d.setUTCDate(d.getUTCDate()+1)){const k=iso(d);
        g+=`<button type="button" class="cal-d${k.slice(0,7)===m?'':' out'}" data-k="${k}"><span class="dn">${d.getUTCDate()}</span></button>`;
        x+=`<div class="cal-x" data-k="${k}" hidden><h4>${name(k,{weekday:'long'})} ${name(k,{day:'numeric',month:'long'})}</h4></div>`}
      g+=`<div class="cal-w"><span class="tg">no plan${mon>LIVE?' yet':''}</span></div>`}
    el.innerHTML=`<div class="cal-g">${g}</div><div class="cal-det">${x}</div>`;return el};
  for(let l=[...cal.querySelectorAll('.calm')].pop();l.dataset.m<LIVE.slice(0,7);l=l.nextElementSibling){
    const d=D(l.dataset.m+'-01');d.setUTCMonth(d.getUTCMonth()+1);l.after(emptyMonth(iso(d).slice(0,7)))}
  const ms=[...cal.querySelectorAll('.calm')];
  if(AS&&LIVE>AS&&ms.some(m=>m.dataset.m===LIVE.slice(0,7))){
    cal.querySelectorAll('.cal-d[data-k]').forEach(b=>{b.classList.toggle('today',b.dataset.k===LIVE);b.classList.toggle('past',b.dataset.k<LIVE)});
    cal.querySelectorAll('.cal-w').forEach(w=>{const k=(w.previousElementSibling||{}).dataset?.k;if(!k)return;
      const mon=new Date(Date.parse(k+'T00:00:00Z')-6*864e5).toISOString().slice(0,10);w.classList.toggle('now',mon<=LIVE&&LIVE<=k)});
    ms.forEach(m=>{const here=m.dataset.m===LIVE.slice(0,7);m.dataset.sel=here?LIVE:'';m.hidden=!here})}
  const nd=AS?Math.round((Date.parse(LIVE)-Date.parse(AS))/864e5):0;
  if(nd>0){const p=cal.querySelector('.cal-stale');p.hidden=false;
    p.innerHTML=`Last run or health data: <b>${new Date(AS+'T00:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short'})}</b> (${nd} day${nd>1?'s':''} ago): done/missed, week km and readiness are as of then. If you've trained since, refresh with <code>/sports-refresh</code>.`}
  let i=Math.max(0,ms.findIndex(m=>!m.hidden));const t=cal.querySelector('.cal-t'),pv=cal.querySelector('.cal-prev'),nx=cal.querySelector('.cal-next'),py=cal.querySelector('.cal-py'),ny=cal.querySelector('.cal-ny');
  const pick=(m,k)=>{m.querySelectorAll('[data-k]').forEach(e=>{if(e.classList.contains('cal-x'))e.hidden=e.dataset.k!==k;else e.classList.toggle('sel',e.dataset.k===k)})};
  const show=j=>{i=j;ms.forEach((m,n)=>m.hidden=n!==i);t.textContent=ms[i].dataset.title;pv.disabled=i===0;nx.disabled=i===ms.length-1;py.disabled=i<12;ny.disabled=i+12>=ms.length};
  ms.forEach(m=>{pick(m,m.dataset.sel);m.querySelectorAll('button[data-k]').forEach(b=>b.onclick=()=>{const on=b.classList.contains('sel');pick(m,on?'':b.dataset.k)})});
  const ti=ms.findIndex(m=>m.dataset.sel);cal.querySelector('.cal-today').onclick=()=>{if(ti<0)return;show(ti);pick(ms[ti],ms[ti].dataset.sel)};
  pv.onclick=()=>show(i-1);nx.onclick=()=>show(i+1);py.onclick=()=>show(i-12);ny.onclick=()=>show(i+12);show(i);
  const add=(k,n)=>new Date(Date.parse(k+'T00:00:00Z')+n*864e5).toISOString().slice(0,10);
  const addM=(k,n)=>{let y=+k.slice(0,4),m=+k.slice(5,7)+n;y+=Math.floor((m-1)/12);m=(m-1)%12+1;if(m<1)m+=12;
    const d=Math.min(+k.slice(8,10),new Date(Date.UTC(y,m,0)).getUTCDate());return `${y}-${String(m).padStart(2,'0')}-${String(d).padStart(2,'0')}`};
  cal.addEventListener('keydown',e=>{const b=e.target.closest&&e.target.closest('.cal-d[data-k]');if(!b||e.altKey||e.ctrlKey||e.metaKey)return;
    const k=b.dataset.k,wd=(new Date(k+'T00:00:00Z').getUTCDay()+6)%7;
    if(e.key==='Escape'){e.preventDefault();pick(ms[i],'');return}
    const to={ArrowLeft:add(k,-1),ArrowRight:add(k,1),ArrowUp:add(k,-7),ArrowDown:add(k,7),PageUp:addM(k,-1),PageDown:addM(k,1),Home:add(k,-wd),End:add(k,6-wd)}[e.key];
    if(!to)return;e.preventDefault();
    const j=ms.findIndex(m=>m.dataset.m===to.slice(0,7)),nb=j<0?null:ms[j].querySelector(`.cal-d[data-k="${to}"]`);if(!nb)return;
    if(j!==i)show(j);pick(ms[j],to);nb.focus()})})();
"""


def first_day():
    """Without runs: the first day with anything on the calendar (gym, other sports, the plan), else today."""
    days = [x["date"] for x in STRENGTH] + [a["start_local"][:10] for a in OTHER] + [w["start"] for w in PLAN["weeks"]]
    return date.fromisoformat(min(days + [TODAY.isoformat()]))


def overview():
    today = date.fromisoformat(UPDATED)  # the last day with data; which week it is and the countdowns go by TODAY
    monday = today - timedelta(days=today.weekday())
    this_monday = TODAY - timedelta(days=TODAY.weekday())
    cur, nxt = plan_week(this_monday), plan_week(this_monday + timedelta(days=7))
    lb = json.loads((DATA / "load.json").read_text())

    # header: phase, week in phase, countdowns
    head = ""
    if cur:
        block = PHASES.block_of(cur)
        head = f'{block.name} · week {block.weeks.index(cur) + 1} of {len(block.weeks)}'
    elif PLAN["weeks"] and (s0 := date.fromisoformat(PLAN["weeks"][0]["start"])) > TODAY:
        head = f'{PHASES.get(PLAN["weeks"][0]["phase"]).name} · starts {s0.strftime("%a %-d %b")}'
    races = "".join(f'<span class="goal"><b>{escape(g["race"])}</b> · {(date.fromisoformat(g["date"]) - TODAY).days} days · target {escape(g.get("target", "–"))}</span>'
                    for g in RACES_DOC["goals"] if date.fromisoformat(g["date"]) >= TODAY)
    for cp in CHECKPOINTS:
        d = date.fromisoformat(cp["date"])
        if d >= TODAY:
            races += f'<span class="goal"><b>{escape(cp["name"])}</b> · {(d - TODAY).days} days · {d.strftime("%a %-d %b")}</span>'

    # the tiles: always the same ones in the same order; one without a value yet says what it's waiting for (not for someone
    # who only trains in the gym, who gets the ones with data)
    tl = []

    def tile(label, cls, value, foot):
        tl.append(f'<div class="tile"><div class="label"><span class="st {cls}">{escape(label)}</span></div><div class="value">{value}</div><div class="foot">{foot}</div></div>')

    def wait(label, why, from_runs=True):
        if not GYM_ONLY:
            tl.append(waiting_tile(label, "arrives with your archive" if from_runs and ARCHIVE_WAITING else why))

    # this week
    runs = [r for r in RUNS if this_monday <= day(r) <= TODAY]
    km = sum((r.get("distance") or 0) for r in runs) / 1000
    if cur:
        planned = [(i, x) for i, d in enumerate(DAYS) for x in week_days(cur)[d] if x["t"] in RUN_SESSIONS]
        due = sum(1 for i, _ in planned if this_monday + timedelta(days=i) <= today)  # up to the last day with data
        cls = "" if today < this_monday else "good" if len(runs) >= due else "warn" if len(runs) == due - 1 else "bad"
        tile("This week", cls, f"{dist_txt(km, '.0f', False)} / {dist_txt(cur['km'], 'g')}",
             f"{len(runs)} of {len(planned)} runs · " + (f"{due} due by today" if today == TODAY else f"data to {today.strftime('%-d %b')}"))
    elif runs:
        tile("This week", "", dist_txt(km, ".0f"), f"{len(runs)} run{'' if len(runs) == 1 else 's'} · no plan this week")
    else:
        up = next_run()
        wait("This week", f"{'next' if RUNS else 'first'} run on {up[0].strftime('%a %-d %b')}" if up else "no plan this week" if PLAN["weeks"] or RUNS else "needs a plan", from_runs=False)
    # easy discipline
    e, t = easy_runs(today - timedelta(days=27), today + timedelta(days=1))
    if t:
        cls = "good" if e / t >= .8 else "warn" if e / t >= .6 else "bad"
        tile("Easy runs really easy", cls, f"{e} of {t}", f"easy and long runs with ≥ {EASY_SHARE:.0%} of the time ≤ {LT1}, last 28 days")
    else:
        wait("Easy runs really easy", "no easy run with heart rate in the last 28 days" if HAS_HR else "needs an easy run with heart rate")
    # pace at the reference HR: median of the last 60 days, from the weekly history (as on Fitness and Reviews)
    v = [(x, y) for x, y, _ in v150_points()]
    hist = v150_weekly()
    if (now := v150_now(hist)) is not None:
        tile(f"Pace at {REF_HR} bpm", v150_cls(now), f"{pace(now)}{PACE_U}", f"last 60 days · last run {pace(v[-1][1])}" + (f" · {V150_BY} aim ≈ {pace(V150_AIM)}" if V150_AIM else ""))
    else:
        wait(f"Pace at {REF_HR} bpm", pace_waits_for())
    # load balance; with few activities the numbers show without a verdict colour
    l28 = lb["last_28d"]
    tg = lb["targets"]
    if l28["share_pct"] is None:  # nothing with heart rate in the last 28 days, or ever
        wait("Load mix", "no activity with heart rate in the last 28 days" if LB_PANES else "needs a run with heart rate")
    else:
        got = set() if l28["low_sample"] else set(l28["status"].values())
        close = "close to " if got & set(NEAR_TXT) and not got & set(OFF) else ""  # like the verdict: only when nothing is flagged
        tile("Load mix", "" if l28["low_sample"] else mix_cls(l28["status"]), f'<span class="mix">{mix_txt(l28["share_pct"], {} if l28["low_sample"] else l28["status"])}</span>',
             f'low / high aerobic / anaerobic, 28 days · {close}target {" / ".join(f"{tg[k][0]}–{tg[k][1]}" for k, _, _ in BUCKETS)}'
             + (f" · {lb['week_kind']} week: not judged" if lb["week_kind"] else " · few activities" if l28["low_sample"] else ""))
    # readiness: the same rule as the calendar dots (readiness_day: HRV, resting HR, and a short night makes it amber)
    hd = [d for d in HEALTH["days"] if d.get("hrv")]
    no_health = "arrives with the next refresh" if "recovery" in MODULES and not HEALTH["days"] else None
    if hd:
        last = hd[-1]
        cls = readiness_day(date.fromisoformat(last["date"]))[0]
        prev = [d["rhr"] for d in HEALTH["days"][-8:-1] if d.get("rhr")]
        avg = st.mean(prev) if prev else (last.get("rhr") or 0)
        short = f' · short night ({last["sleep_min"] / 60:.1f} h)' if last.get("sleep_min") and last["sleep_min"] < SHORT_NIGHT_H * 60 else ""
        tile("Readiness", cls, f'{last["hrv"]} ms HRV', (f'range {last["hrv_lo"]}–{last["hrv_hi"]} · ' if last.get("hrv_lo") is not None else "") + f'resting HR {last.get("rhr", "–")} (7-day avg {avg:.0f}){short}')
    else:
        wait("Readiness", no_health or "needs a watch that measures HRV", from_runs=False)
    sl = [d["sleep_min"] for d in HEALTH["days"][-7:] if d.get("sleep_min")]
    if sl:
        h = st.mean(sl) / 60
        tile("Sleep", "good" if h >= 7 else "warn" if h >= 6 else "bad", f"{h:.1f} h", "average, last 7 nights")
    else:
        wait("Sleep", no_health or "needs a watch worn at night", from_runs=False)
    tiles_html = ("" if RUNS or GYM_ONLY else no_runs_box()) + (f'<div class="grid tiles">{"".join(tl)}</div>' if tl else "")

    # load mix: the 28-day bars from load.html, plus a tick for the last 7 days
    keys = [b[0] for b in BUCKETS]
    panes = LB_PANES or [("28", "Last 28 days", mix_bars(lb["targets"], [l28["share_pct"][x] for x in keys], None if l28["low_sample"] else l28["status"]) if l28["share_pct"] else "")]
    mix = (f'<div class="card"><h3>Load mix</h3><p class="desc">Share of load ({RUNS_PLUS}) in each bucket vs the {PHASES.get(lb["phase"]).name.lower()} target (dashed box). '
           f'The last 7 days show where the mix is heading.</p>'
           + f'<div id="w-lb"></div>{win_panes("lb", panes, "28")}'
           + f'<p class="small"><b>Last 28 days: {escape(lb["verdict"] or lb["reason"])}</b>' + (" Few activities: read as a direction." if l28["low_sample"] and lb["verdict"] else "")
           + ' <a href="load.html#load-balance">Details on Load →</a></p></div>') if LB_PANES or l28["share_pct"] else ""

    weeks_html = "".join(week_block(label, w, TODAY) for label, w in (("This week", cur), ("Next week", nxt)) if w)
    # the calendar and the two weeks as tabs, while both are being compared
    m0 = today.replace(day=1)
    # from config.json → calendar_from, else two seasons back (never before the first run's month)
    first = CAL_FROM or max(date(today.year - 2 - (today.month < SEASON_START), SEASON_START, 1), (day(RUNS[0]) if RUNS else first_day()).replace(day=1))
    cal_months = []
    while first < m0:
        cal_months.append(first)
        first = (first + timedelta(days=32)).replace(day=1)
    # future: every month the plan or a goal race reaches, and at least the one after today's: the real today, however old
    # the last data is (a page opened long after its build adds the months it lacks itself: CAL_JS)
    last = max([date.fromisoformat(PLAN["weeks"][-1]["start"]) + timedelta(days=6)] if PLAN["weeks"] else [], default=m0)
    last = max([last] + [date.fromisoformat(g["date"]) for g in RACES_DOC["goals"]])
    last = max(last, (max(m0, date.today().replace(day=1)) + timedelta(days=32)).replace(day=1))
    while m0 <= last:
        cal_months.append(m0)
        m0 = (m0 + timedelta(days=32)).replace(day=1)
    wk_tabs = [("cal", "Calendar", month_calendar(cal_months, today)), *([("wk", "This week and next", weeks_html)] if weeks_html else [])]
    weeks_html = f'<div class="card weeks"><div id="w-ovw"></div>{win_panes("ovw", wk_tabs, "cal")}</div>'

    rev = ""
    if REVIEWS:
        r = REVIEWS[0]
        ul = lambda xs: "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in xs) + "</ul>"
        rev = box("abs", f'Latest review · {fdate(r["date"])}',
                  f'<p><b>{escape(r["verdict"])}</b></p>'
                  + "<p><b>Plan changes</b></p>" + (ul(r["changes"]) if r["changes"] else "<p>None.</p>")
                  + ("<p><b>What to watch</b></p>" + ul(r["watch_next"]) if r.get("watch_next") else "")
                  + f'<p><a href="reviews.html#r-{r["date"]}">Full review</a> · <a href="reviews.html">all reviews</a></p>')

    # trends: weekly km (last 12 weeks, plan where it exists) and pace at the reference HR (this season)
    wk = weekly_km()
    mons = [monday - timedelta(weeks=i) for i in range(11, -1, -1)]
    km_act = [{"x": ms(m.isoformat()), "y": round(wk[m][0], 1) if m in wk else 0, "title": "Week of " + m.strftime("%-d %b"), "label": "ran"} for m in mons]
    km_plan = [{"x": ms(m.isoformat()), "y": plan_week(m)["km"], "title": "Week of " + m.strftime("%-d %b"), "label": "planned"} for m in mons if plan_week(m)]
    season0 = period_start(period_of(today, "season"), "season")
    cut = ms(season0.isoformat())
    # every point since recent_from; the window selector (this season by default) picks the range in the page
    v_pts = [v150_point(x, y, r) for x, y, r in v150_points()]
    # faint context: the centred 4-month rolling median, as on Fitness (uses later runs, so its newest 60 days still move)
    v_cen = [{"x": x, "y": y} for x, y in rolling_median(v, days=120, min_n=4) if y]
    # one point per run, plus the data's last day: the 60-day median as known that day (the last one is the tile's value)
    v_roll = [{"x": x, "y": y} for x, y in v150_trailing()]
    v_win = [{"label": f"Season {season0.year % 100}/{season0.year % 100 + 1}", "value": cut, "on": True},
             {"label": "3 months", "value": ms((today - timedelta(days=91)).isoformat())},
             {"label": "12 months", "value": ms((today - timedelta(days=365)).isoformat())},
             {"label": f"Since {RECENT_TXT}", "value": ms(RECENT)}]

    plan_to = date.fromisoformat(PLAN["weeks"][-1]["start"]).strftime("%B %Y") if PLAN["weeks"] else ""
    pages = [("plan.html", "Plan", f"The plan to {plan_to}: week by week, templates, paces, leg day, rules." if plan_to else "No plan yet."),
             ("reviews.html", "Reviews", "Every training review: what happened, what changed and whether it worked."),
             ("load.html", "Load", "Load balance vs the phase target, weekly and monthly load, time per HR zone."),
             ("recovery.html", "Recovery", "HRV, resting HR, sleep, readiness vs how runs went, observations."),
             ("fitness.html", "Fitness", f"Pace at {REF_HR} bpm, HR at fixed paces, drift on long runs."),
             ("races.html", "Races", "Next races and race plans, endurance curve, results, PRs, build-ups."),
             ("history.html", "History", "Volume by week, season and month, breaks and shoes" + (", and a tab per sport." if OTHER_SPORTS or OTHER else ".")),
             *([("history.html#analyses", "Analyses", f"{len(AN)} one-off analys{'is' if len(AN) == 1 else 'es'}; newest: {escape(max(AN, key=lambda a: a.get('date', ''))['title'])}.")] if (AN := CFG.get("analyses", [])) else []),
             *[tuple(x) for x in CFG.get("links", [])]]  # config.json → links: [href, title, description] of the athlete's own pages
    links = '<div class="grid links">' + "".join(f'<a class="tile" href="{h}"><div class="value sm">{n} →</div><div class="foot">{d}</div></a>'
                                                 for h, n, d in pages if shown(h.split("#")[0])) + "</div>"
    # the pages left out for want of data (not those of a module that's off), and what brings each
    names = {h: n for _, g in template.NAV_GROUPS for h, n in g}
    by_why = defaultdict(list)
    for h, why in LEFT_OUT_WHY.items():
        by_why[why].append(names[h])
    if by_why:
        links += ('<p class="small">Not shown yet: ' + "; ".join(f'{" and ".join(ns)} ({why.removeprefix("appears ")})' for why, ns in by_why.items()) + ".</p>")

    has_data = RUNS or HEALTH["days"] or STRENGTH or OTHER
    trends = mix + ('<div class="grid two">\n' + (card("c-km", f"Weekly {DIST_U}, last 12 weeks", "Line = what you ran" + (f"; dots = the plan (from {date.fromisoformat(PLAN['weeks'][0]['start']).strftime('%-d %b')})" if PLAN["weeks"] else "") + ".")
        + "\n" + ("" if not v_pts else card("c-v150", f"Pace at {REF_HR} bpm", "Each dot is an easy or long run; the line is the median of the previous 60 days, up to the latest data" + (f" (<b>now {pace(v_roll[-1]['y'])}</b>)" if v_roll else "") + ". Faint: the rolling median from <a href=\"fitness.html\">Fitness</a>. Faster is up."))) + "\n</div>" if RUNS else "")
    body = f"""
<h1>How training is going</h1>
<p class="lede">{escape(head)}{" · " if head else ""}{f"{'data' if head else 'Data'} to {fdate(UPDATED, True)}. " if has_data else "No data yet. "}A summary of the other pages; dots are green / amber / red against the plan's own rules.</p>
<div class="goals">{races}</div>
{tiles_html}
{weeks_html}
{rev}
{f"<h2>Trends</h2>{chr(10)}{trends}" if trends else ""}
<h2>Pages</h2>
{links}
"""
    data = {"kmA": km_act, "kmP": km_plan, "v": v_pts, "vr": v_roll, "vc": v_cen, "vWin": v_win}
    script = (win_toggle("lb", panes, "28") if mix else "") + (win_toggle("ovw", wk_tabs, "cal") if len(wk_tabs) > 1 else "") + CAL_JS + r"""
if($('#c-km'))lineChart($('#c-km'),{height:220,x:{type:'time'},y:{fmt:'km',min:0},series:[{name:'Ran',color:'var(--s1)',points:DATA.kmA,dots:true,r:3},
  {name:'Planned',color:'var(--s2)',points:DATA.kmP,line:false,dots:true,r:4}]});
if($('#c-v150'))(function(){const root=$('#c-v150'),from=c=>a=>a.filter(p=>p.x>=c),c0=DATA.vWin.find(o=>o.on).value;
  const o={height:220,x:{type:'time',min:c0},y:{fmt:'pace',invert:true},hlines:$AIM,
    series:[{name:'Run',color:'var(--s1)',all:DATA.v,line:false,dots:true,r:3.5,dotOpacity:.6},{name:'60-day median',color:'var(--s2)',all:DATA.vr,gap:60*86400000,noTip:true},
      {name:'Rolling median (hindsight)',color:'var(--s2)',all:DATA.vc,opacity:.3,back:true,noTip:true}]};
  const pick=c=>{o.x.min=c;o.series.forEach(s=>s.points=from(c)(s.all))};pick(c0);lineChart(root,o);
  toggle(root,DATA.vWin,c=>{pick(c);root._redraw()})})();
""".replace("$AIM", v150_hlines())
    return page("index.html", "Running overview", "How training is going: this week, readiness, load balance, the latest review and trends.", body, data, script, UPDATED, toc=False)
