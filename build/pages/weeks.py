"""Plan weeks shared by the plan, reviews and overview: which week a date falls in, its days, what was done."""

from datetime import date, timedelta
from functools import cache
from html import escape


from .common import DAYS, LEG_ROUTINES, TEAM, OTHER, PHASES, PLAN, RACES_DOC, RUNS, STRENGTH, UPDATED, day, dist_txt, routine_key, \
    strength_plan_for


def week_days(w):
    """Sessions per day, with leg session A on Tuesday PM (or legs_day) and the short session B on legs_b (none in race weeks).
    B on A's day (football weeks) is one session: A + B, jumps first, about half B's jumps."""
    days = {d: [s for s in w["days"].get(d, []) if s] for d in DAYS}
    a_day = w.get("legs_day", "tue")
    merged = w["legs"] != "none" and w.get("legs_b") == a_day
    if w["legs"] != "none":
        rx, label = PHASES.get(w["phase"]).leg_rx, w["legs"]
        if rx:  # without one (plan.json → leg_rx), just heavy or light
            sets, reps, rir = rx  # a light A is 2 sets of the same reps at the last heavy weights, 3+ RIR
            label += f" · 2 × {reps} @ 3+ RIR" if w["legs"] == "light" else f" · {sets} × {reps} @ {rir} RIR"
        days[a_day].append({"t": "legs", "txt": ("A + B (PM): " if merged else "A (PM): ") + label
                            + (", half the jumps" if merged else ""), "km": 0, "rx": bool(rx and LEG_ROUTINES), "variant": "A + B" if merged else "A"})
    if w.get("legs_b") and not merged:
        days[w["legs_b"]].append({"t": "legs", "txt": "B: short, 15–20'" + (", light" if w["deload"] else ""), "km": 0, "variant": "B"})
    days_gym(w, days)
    return days


def week_gym(w):
    """The strength plan's sessions in plan week w: {day: routine key}, from the plan in force that week (strength_plans.json →
    schedule) with the week's own changes on top (plan.json → weeks[].gym; null drops a day)."""
    sp = strength_plan_for(w["start"])
    sched = {**(sp or {}).get("schedule", {}), **w.get("gym", {})}
    return sp, {d: k for d, k in sched.items() if k}


@cache
def gym_planned():
    """Does any plan week hold strength-plan sessions? The pages' keys then name gym sessions next to leg sessions."""
    return any(week_gym(w)[1] for w in PLAN["weeks"])


def days_gym(w, days):
    """Adds the strength plan's sessions to a week's days as {t: gym, routine, legs}. A routine tagged heavy legs (strength_plans.json
    → legs) shows the phase's leg prescription, as leg session A does; in easier, taper and race weeks heavy legs become light."""
    sp, sched = week_gym(w)
    if not sched:
        return
    names = {routine_key(n): n.split(" · ")[0] for n, _, _ in sp.get("routines", [])}
    rx = PHASES.get(w["phase"]).leg_rx
    for d in DAYS:
        if not (k := sched.get(d)):
            continue
        legs = sp.get("legs", {}).get(k, "none")
        if legs == "heavy" and (w["deload"] or w.get("label") == "taper" or w["tag"] == "race"):
            legs = "light"
        txt = names.get(k, k)
        if legs != "none":
            txt += f" · legs {legs}"
            if rx:
                sets, reps, rir = rx
                txt += f" · 2 × {reps} @ 3+ RIR" if legs == "light" else f" · {sets} × {reps} @ {rir} RIR"
        days[d].append({"t": "gym", "txt": txt, "km": 0, "routine": k, "legs": legs, "rx": bool(rx and legs != "none")})


RUN_SESSIONS = ("easy", "long", "quality", "race")


# ── single-run spikes (docs/metrics.md → Spikes; Frandsen et al. 2025, docs/coaching.md) ──────────────────────
# A run more than SPIKE_OVER longer than the longest run of the previous SPIKE_DAYS days went with ~1.6× the injury rate
# in 5,205 runners (> 100% longer: ~2.3×). Runs and planned runs alike: the plan is checked against what was run.
SPIKE_DAYS = 30
SPIKE_OVER = 0.10


def _spikes(events):
    """events [(date, km, item)], any order → [(item, km, ref_km)] for each one more than SPIKE_OVER longer than the
    longest event of the SPIKE_DAYS days before its day (none without an earlier event in that window)."""
    events = sorted(events, key=lambda e: e[0])
    out = []
    for d, km, item in events:
        ref = max((k for d2, k, _ in events if d - timedelta(days=SPIKE_DAYS) <= d2 < d), default=0)
        if ref and km > ref * (1 + SPIKE_OVER):
            out.append((item, km, ref))
    return out


def _run_events():
    return [(day(r), (r.get("distance") or 0) / 1000, ("run", r)) for r in RUNS if r.get("distance")]


def _planned_events():
    """Planned runs after the last day with data (those before it are done or missed: the runs count instead)."""
    last = date.fromisoformat(UPDATED)
    out = []
    for w in PLAN["weeks"]:
        s0 = date.fromisoformat(w["start"])
        for i, d in enumerate(DAYS):
            dd = s0 + timedelta(days=i)
            for x in w["days"].get(d, []):
                if x and x["t"] in RUN_SESSIONS and x.get("km") and dd > last:
                    out.append((dd, x["km"], ("plan", dd, x)))
    return out


@cache
def run_spikes():
    """{run id: (km, longest of the previous 30 days)} for the runs that were spikes."""
    return {it[1]["id"]: (km, ref) for it, km, ref in _spikes(_run_events())}


@cache
def planned_spikes():
    """[(date, session, km, ref_km)] for the planned runs still to come that would be spikes, judged against the runs
    done and the planned runs before them."""
    return [(it[1], it[2], km, ref) for it, km, ref in _spikes(_run_events() + _planned_events()) if it[0] == "plan"]


def spike_pct(km, ref):
    """How much longer, in whole %; a spike just over the limit reads one more than it (10.4% → +11%, never +10%)."""
    x, lim = (km / ref - 1) * 100, round(SPIKE_OVER * 100)
    return max(round(x), lim + 1) if x > lim else round(x)


def spike_txt(km, ref):
    """"+15% on the longest run of the previous 30 days (13.0 km)"."""
    return f"+{spike_pct(km, ref)}% on the longest run of the previous {SPIKE_DAYS} days ({dist_txt(ref, '.1f')})"


def spike_week_txt(s0):
    """One sentence on the spikes in the plan week starting s0 (runs done and runs still planned), or ""."""
    end = s0 + timedelta(days=7)
    done = [(day(r), r.get("name") or "Run", km, ref) for r in RUNS if s0 <= day(r) < end and r["id"] in run_spikes()
            for km, ref in [run_spikes()[r["id"]]]]
    todo = [(d, x["txt"].split(" · ")[0], km, ref) for d, x, km, ref in planned_spikes() if s0 <= d < end]
    if not done and not todo:
        return ""
    items = "; ".join(f'{d.strftime("%a")} {escape(n)}: {spike_txt(km, ref)}' for d, n, km, ref in done + todo)
    return (f'<b>Longer than recent runs</b> · {items}. A run more than {SPIKE_OVER:.0%} longer than the longest of the previous '
            f'{SPIKE_DAYS} days went with ~1.6× the injury rate (Frandsen et al. 2025): step long runs up gradually, '
            'and take it easy around a planned spike such as a race.')


# ══ index.html ═══════════════════════════════════════════════════════════════

def plan_week(monday: date):
    return next((w for w in PLAN["weeks"] if w["start"] == monday.isoformat()), None)


def legs_elsewhere(dd):
    """How many of dd's planned leg sessions were done another day of the week. A session counts for its own day first; only the
    spare ones (more than that day planned) make up for days left without, in the week's order."""
    monday = dd - timedelta(days=dd.weekday())
    w = plan_week(monday)
    if not w:
        return 0
    days = week_days(w)
    left, spare = [], 0
    for i, d in enumerate(DAYS):
        n_plan = sum(1 for x in days[d] if x["t"] == "legs")
        n_done = sum(1 for x in STRENGTH if x["leg"] and x["date"] == (monday + timedelta(days=i)).isoformat())
        left.append(max(n_plan - n_done, 0))
        spare += max(n_done - n_plan, 0)
    return min(left[dd.weekday()], max(spare - sum(left[:dd.weekday()]), 0))


def gym_week(dd):
    """(planned gym sessions before dd's day, logged gym sessions in dd's week) for matching strength-plan sessions:
    any day of the week counts, in order."""
    monday = dd - timedelta(days=dd.weekday())
    w = plan_week(monday)
    before = sum(1 for d in DAYS[:dd.weekday()] for x in week_days(w)[d] if x["t"] == "gym") if w else 0
    n_week = sum(1 for x in STRENGTH if monday.isoformat() <= x["date"] <= (monday + timedelta(days=6)).isoformat())
    return before, n_week


def gym_missed(dd, planned, today):
    """How many of dd's planned gym sessions went undone, once its week is over (0 before that)."""
    monday = dd - timedelta(days=dd.weekday())
    n = sum(1 for x in planned if x["t"] == "gym")
    if not n or monday + timedelta(days=6) >= today:
        return 0
    before, n_week = gym_week(dd)
    return sum(1 for k in range(n) if before + k >= n_week)


def day_done(dd, planned, today):
    """What was actually done on a plan day: ✓ km · median HR per run, ✓ a team sport (config.json → sports.load) · minutes
    played, ✓ leg session (Hevy). ✗ for a missed run or team-sport session once the day is over, and for a planned leg session once its week is over
    without enough leg sessions in Hevy (any day of the week counts; the week's planned leg sessions are matched in order)."""
    done = [r for r in RUNS if day(r) == dd]
    team = [a for a in OTHER if date.fromisoformat(a["start_local"][:10]) == dd and a["sport"] in TEAM]
    out = "".join(f'<span class="done"><i>{dist_txt((r.get("distance") or 0) / 1000, ".1f")}</i> · <i>{f'{r["hr_med"]} bpm' if r.get("hr_med") else "no HR"}</i></span>' for r in done)
    for a in team:
        t = TEAM[a["sport"]]
        played = f" · {a['played'] / 60:.0f}' played" if a.get("played") else ""
        tip = (f' title="Estimated from HR: time with HR ≥ {t["play_hr"]} bpm, out of {a["duration"] / 60:.0f}\' recorded"'
               if a.get("played") else "")
        out += f'<span class="done"{tip}>{t["label"]}{played}</span>'
    out += "".join(f'<span class="done" title="{escape(x["title"])}">Legs · {x["leg_sets"]} sets</span>' for x in STRENGTH if x["leg"] and x["date"] == dd.isoformat())
    monday = dd - timedelta(days=dd.weekday())
    w = plan_week(monday)
    if w and week_gym(w)[1]:  # a week with strength-plan sessions: the gym sessions without legs count too
        out += "".join(f'<span class="done" title="{escape(x["title"])}">Gym · {x["sets"]} sets</span>' for x in STRENGTH
                       if not x["leg"] and x["date"] == dd.isoformat())
        out += '<span class="miss">no gym session</span>' * gym_missed(dd, planned, today)
    if dd < today and not done and any(x["t"] in RUN_SESSIONS for x in planned):
        out += '<span class="miss">not run</span>'
    for sp in dict.fromkeys(x["t"] for x in planned if x["t"] in TEAM):  # a planned team sport with no session that day
        if dd < today and not any(a["sport"] == sp for a in team):
            out += f'<span class="miss">no {TEAM[sp]["label"].lower()}</span>'
    monday = dd - timedelta(days=dd.weekday())
    if any(x["t"] == "legs" for x in planned) and monday + timedelta(days=6) < today:
        n_done = sum(1 for x in STRENGTH if x["leg"] and x["date"] == dd.isoformat())
        out += '<span class="miss">no leg session</span>' * (sum(1 for x in planned if x["t"] == "legs") - n_done - legs_elsewhere(dd))
    return out


RACE_RUNS = {x["id"]: x for x in RACES_DOC["races"]}  # past races (races.json → races), keyed by Strava id
