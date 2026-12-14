"""Before the first run: the quiet box that says what comes next, the overview tiles that wait for data, and who trains
only in the gym (build/guide.py → gym_only). A page with nothing at all to show without runs puts no_runs_box() in its place."""

from datetime import date, timedelta
from html import escape

import guide  # reads only the project's files: no page module

from metrics import SLOPE_RUNS, slope_runs

from .common import PLAN, RUNS, RUNS_DOC, TODAY, UPDATED, V150_DAYS, V150_ROUGH, box, v150_points, v150_win
from .weeks import DAYS, RUN_SESSIONS

_SETUP = guide.setup_summary()
GYM_ONLY = not RUNS and guide.gym_only()
ARCHIVE_WAITING = not RUNS and _SETUP["history"] == "waiting"  # asked for, not here yet


def next_run():
    """(date, session) of the first planned run from today on, or None."""
    for w in PLAN["weeks"]:
        for i, d in enumerate(DAYS):
            dd = date.fromisoformat(w["start"]) + timedelta(days=i)
            for x in w["days"].get(d, []):
                if dd >= TODAY and x and x["t"] in RUN_SESSIONS:
                    return dd, x
    return None


def no_runs_box():
    """Why there are no runs on this page, and the one next step."""
    setup = ' <a href="guide.html">Continue setup →</a>' if _SETUP["in_setup"] else ""
    if GYM_ONLY:
        return box("note", "No runs yet", "<p>This page fills in once you record some runs.</p>")
    if ARCHIVE_WAITING:
        return box("note", "Your runs are on their way", "<p>When Strava emails your archive, unzip it into <code>strava-export/</code> and say "
                   f"“the archive is here”.{setup}</p>")
    if nxt := next_run():
        return box("note", "No runs yet", f'<p>Next up: <b>{nxt[0].strftime("%a %-d %b")}, {escape(nxt[1]["txt"])}</b>. It shows up here after the '
                   f"next refresh.{setup}</p>")
    if setup:
        return box("note", "Nothing here yet", f"<p>Connect your watch or app: say “set me up”.{setup}</p>")
    return box("note", "No runs yet", "<p>Your first run shows up here after the next refresh.</p>")


def pace_waits_for():
    """What the pace at the reference HR still needs. First the link between heart rate and speed (metrics.py → pooled_slope:
    SLOPE_RUNS steady runs with heart rate in a calendar year), then V150_ROUGH easy or long runs in the last V150_DAYS days."""
    if RUNS_DOC.get("hr_speed_slope") is None:
        left, what = SLOPE_RUNS - slope_runs(RUNS), "steady run"
        if left == SLOPE_RUNS:
            return f"needs {SLOPE_RUNS} steady runs with heart rate"
    else:
        n = len(v150_win(v150_points(), date.fromisoformat(UPDATED)))
        left, what = V150_ROUGH - n, "easy run"
        if not n:
            return f"needs {V150_ROUGH} easy runs with heart rate in {V150_DAYS} days"
    return f"{left} more {what}{'' if left == 1 else 's'} with heart rate to go" if left > 0 else "needs steady running near that heart rate"


def waiting_tile(label, why):
    """A tile in its place before it has a value: what it's waiting for, in a few words."""
    return f'<div class="tile wait"><div class="label">{escape(label)}</div><div class="value">–</div><div class="foot">{escape(why)}</div></div>'
