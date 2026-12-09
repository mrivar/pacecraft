"""Plan weeks shared by the plan, reviews and overview: which week a date falls in, its days, what was done."""

from datetime import date, timedelta
from html import escape


from .common import DAYS, TEAM, LEG_RX, OTHER, PLAN, RACES_DOC, RUNS, STRENGTH, day, dist_txt


def week_days(w):
    """Sessions per day, with leg session A on Tuesday PM (or legs_day) and the short session B on legs_b (none in race weeks).
    B on A's day (football weeks) is one session: A + B, jumps first, about half B's jumps."""
    days = {d: [s for s in w["days"].get(d, []) if s] for d in DAYS}
    a_day = w.get("legs_day", "tue")
    merged = w["legs"] != "none" and w.get("legs_b") == a_day
    if w["legs"] != "none":
        sets, reps, rir = LEG_RX[w["phase"]]
        rx = f"light · 2 × {reps} @ 3+ RIR" if w["legs"] == "light" else f"heavy · {sets} × {reps} @ {rir} RIR"
        days[a_day].append({"t": "legs", "txt": ("A + B (PM): " if merged else "A (PM): ") + rx
                            + (", half the jumps" if merged else ""), "km": 0, "rx": True})
    if w.get("legs_b") and not merged:
        days[w["legs_b"]].append({"t": "legs", "txt": "B: short, 15–20'" + (", light" if w["deload"] else ""), "km": 0})
    return days


# ══ index.html ═══════════════════════════════════════════════════════════════

RUN_SESSIONS = ("easy", "long", "quality", "race")


def plan_week(monday: date):
    return next((w for w in PLAN["weeks"] if w["start"] == monday.isoformat()), None)


def day_done(dd, planned, today):
    """What was actually done on a plan day: ✓ km · median HR per run, ✓ a team sport (config.json → sports.load) · minutes
    played, ✓ leg session (Hevy). ✗ for a missed run or team-sport session once the day is over, and for a planned leg session once its week is over
    without enough leg sessions in Hevy (any day of the week counts; the week's planned leg sessions are matched in order)."""
    done = [r for r in RUNS if day(r) == dd]
    team = [a for a in OTHER if date.fromisoformat(a["start_local"][:10]) == dd and a["sport"] in TEAM]
    out = "".join(f'<span class="done"><i>{dist_txt((r.get("distance") or 0) / 1000, ".1f")}</i> · <i>{r.get("hr_med") or "–"} bpm</i></span>' for r in done)
    for a in team:
        t = TEAM[a["sport"]]
        played = f" · {a['played'] / 60:.0f}' played" if a.get("played") else ""
        tip = (f' title="Estimated from HR: time with HR ≥ {t["play_hr"]} bpm, out of {a["duration"] / 60:.0f}\' recorded"'
               if a.get("played") else "")
        out += f'<span class="done"{tip}>{t["label"]}{played}</span>'
    out += "".join(f'<span class="done" title="{escape(x["title"])}">Legs · {x["leg_sets"]} sets</span>' for x in STRENGTH if x["leg"] and x["date"] == dd.isoformat())
    if dd < today and not done and any(x["t"] in RUN_SESSIONS for x in planned):
        out += '<span class="miss">not run</span>'
    for sp in dict.fromkeys(x["t"] for x in planned if x["t"] in TEAM):  # a planned team sport with no session that day
        if dd < today and not any(a["sport"] == sp for a in team):
            out += f'<span class="miss">no {TEAM[sp]["label"].lower()}</span>'
    monday = dd - timedelta(days=dd.weekday())
    if any(x["t"] == "legs" for x in planned) and monday + timedelta(days=6) < today and (w := plan_week(monday)):
        days = week_days(w)
        before = sum(1 for d in DAYS[:dd.weekday()] for x in days[d] if x["t"] == "legs")
        n_done = sum(1 for x in STRENGTH if x["leg"] and monday.isoformat() <= x["date"] <= (monday + timedelta(days=6)).isoformat())
        missed = sum(1 for k, _ in enumerate(y for y in planned if y["t"] == "legs") if before + k >= n_done)
        out += '<span class="miss">no leg session</span>' * missed
    return out


RACE_RUNS = {x["id"]: x for x in RACES_DOC["races"]}  # past races (races.json → races), keyed by Strava id
