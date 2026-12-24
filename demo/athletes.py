"""The demo athlete, changed: what can be taken away from it or made unusual, the options that name those changes, and the
base athlete they start from. Used by build/check_pages.py (the scenarios, --show and --with) and demo/studio.py (the same, picked on a page).

A change is a function of the project folder. It edits what the engine reads (snapshots, streams, plan, config) before
anything is measured or built, so the pages are the real ones. An option (OPTIONS) is a question with a few answers, each
a tuple of changes; the first answer is the demo athlete as it is. A new one: add it here, and --with has it.
"""

import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable

ENGINE = Path(__file__).resolve().parent.parent
SHOWN = ENGINE / "demo" / "scenarios"  # the athletes kept to look at (ignored by git), and the base one in .base/


# ── changing a project ───────────────────────────────────────────────────────

def edit_json(path: Path, fn):
    doc = json.loads(path.read_text())
    fn(doc)
    path.write_text(json.dumps(doc, ensure_ascii=False))


def keep_hr(keep: Callable[[int, int], bool]):
    """Take the heart rate out of every run but those keep(i, n) says, oldest first."""
    def change(root: Path):
        files = sorted((root / ".cache" / "streams").glob("*.gz"), key=lambda f: int(re.sub(r"\D", "", f.name)))
        dates = {str(r["id"]): r["start_local"] for r in json.loads((root / "data" / "runs.json").read_text())["runs"]}
        files.sort(key=lambda f: dates.get(f.name.split(".")[0], ""))
        for i, f in enumerate(files):
            if keep(i, len(files)):
                continue
            with gzip.open(f, "rt") as fh:
                doc = json.load(fh)
            doc["hr"] = None
            with gzip.open(f, "wt") as fh:
                json.dump(doc, fh)
        for f in (root / "data" / "snapshots").glob("runs_*.json"):
            edit_json(f, lambda d: [r.pop(k) for r in d.get("runs", []) for k in list(r) if "hr" in k.lower() or "heart" in k.lower()])
    return change


def no_streams(root: Path):
    for f in (root / ".cache" / "streams").glob("*.gz"):
        f.unlink()


def no_history(root: Path):
    (root / "data" / "v150_weekly.json").unlink(missing_ok=True)


def runs_kept(keep):
    """Only the newest `keep` runs (0: none yet), and no past races, reviews or kept history that would know of others.
    A single one is the newest easy run under 55 min: the newest of all is a 20 km long run or intervals on some weekdays."""
    def change(root: Path):
        snaps = sorted((root / "data" / "snapshots").glob("runs_*.json"))
        runs = sorted((r for f in snaps for r in json.loads(f.read_text())["runs"]), key=lambda r: r["start_local"])
        if keep == 1:
            runs = [r for r in runs if "Easy" in r["name"] and r["moving_time"] < 55 * 60]
        newest = {r["id"] for r in runs[-keep:]} if keep else set()
        for f in snaps:
            edit_json(f, lambda d: d.update(runs=[r for r in d["runs"] if r["id"] in newest]))
        edit_json(root / "data" / "races.json", lambda r: r.update(races=[]))
        edit_json(root / "data" / "reviews.json", lambda r: r.update(entries=[]))
        no_history(root)
    return change


def no_health(root: Path):
    """No watch that gives HRV or sleep: no source for them either, so no recovery page."""
    edit_json(root / "config.json", lambda c: c["sources"].pop("wellness"))
    for f in (root / "data" / "snapshots").glob("coros_*.json"):
        f.unlink()


def no_gym(root: Path):
    for f in (root / "data" / "snapshots").glob("strength_*.json"):
        f.unlink()


def no_gym_app(root: Path):
    """No gym log connected: no strength page either."""
    edit_json(root / "config.json", lambda c: c["sources"].pop("strength"))
    no_gym(root)


def light_leg_day(root: Path):
    """Today's gym session: a light "Leg B + Shoulders", 6 of its 14 sets on legs, so its name decides that it's a leg session."""
    f = max((root / "data" / "snapshots").glob("strength_*.json"))
    ex = lambda name, muscle, n: {"name": name, "muscle": muscle, "secondary": [], "equipment": "dumbbell", "type": "weight_reps",  # noqa: E731
                                  "sets": [{"kind": "working", "kg": 15, "reps": 12}] * n}
    day = date.today().isoformat()
    edit_json(f, lambda d: d["sessions"].append(
        {"id": "light-leg-b", "start": f"{day}T10:00:00+00:00", "end": f"{day}T10:50:00+00:00", "title": "Leg B + Shoulders",
         "exercises": [ex("Lateral Raise (Dumbbell)", "shoulders", 8), ex("Standing Calf Raise", "calves", 6)]}))


def first_leg_day_skipped(root: Path):
    """Last week's plan: legs on Tuesday and Thursday. Tuesday's skipped, Thursday's done, no other leg session that week."""
    light_leg_day(root)
    monday = date.today() - timedelta(days=date.today().weekday() + 7)
    week = {(monday + timedelta(days=i)).isoformat() for i in range(7)}
    thu = (monday + timedelta(days=3)).isoformat()

    def log(d):
        d["sessions"] = [x for x in d["sessions"] if x["start"][:10] not in week]
        for x in d["sessions"]:
            if x["id"] == "light-leg-b":
                x.update(start=f"{thu}T10:00:00+00:00", end=f"{thu}T10:50:00+00:00")
    for f in (root / "data" / "snapshots").glob("strength_*.json"):
        edit_json(f, log)

    def days(p):
        for w in p["weeks"]:
            if w["start"] == monday.isoformat():
                w.pop("legs", None)
                for d in w["days"]:
                    w["days"][d] = [x for x in w["days"][d] if x["t"] != "legs"]
                w["days"]["tue"].append({"t": "legs", "txt": "A: heavy"})
                w["days"]["thu"].append({"t": "legs", "txt": "B: short"})
    edit_json(root / "data" / "plan.json", days)


def other_sports(root: Path):
    """Climbing every week (8 sessions), padel (5) and one swim in the Strava archive: History gets a tab for climbing and
    padel, the swim goes to Other."""
    import csv
    f = root / "strava-export" / "activities.csv"
    with open(f, newline="") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    today = date.today()
    new = [("Rock Climb", "Bouldering", 7 * i + 2, 80, 108) for i in range(8)] + [("Padel", "Padel", 9 * i + 4, 70, 131) for i in range(5)] \
        + [("Swim", "Pool swim", 20, 45, 120)]
    for n, (kind, name, ago, mins, hr) in enumerate(new):
        when = datetime.combine(today - timedelta(days=ago), datetime.min.time()).replace(hour=18)
        row = dict.fromkeys(head, "")
        row.update({"Activity ID": str(9_900_000_000 + n), "Activity Date": when.strftime("%b %d, %Y, %I:%M:%S %p"), "Activity Name": name,
                    "Activity Type": kind, "Elapsed Time": str(mins * 60), "Moving Time": str(mins * 60), "Average Heart Rate": str(hr)})
        rows.append([row[h] for h in head])
    with open(f, "w", newline="") as fh:
        csv.writer(fh).writerows(rows)


def no_observations(root: Path):
    edit_json(root / "data" / "observations.json", lambda o: o.update(entries=[]))


def no_plan(root: Path):
    edit_json(root / "data" / "plan.json", lambda p: p.update(weeks=[]))
    edit_json(root / "data" / "races.json", lambda r: r.update(goals=[]))


def plan_starts_next_week(p):
    nxt = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    for i, w in enumerate(p["weeks"]):
        w["start"] = (nxt + timedelta(weeks=i)).isoformat()


def units(name):
    return lambda root: edit_json(root / "config.json", lambda c: c.update(units=name))


def setup(**state):
    """Setup under way, with no running history yet."""
    def change(root: Path):
        (root / "strava-export" / "activities.csv").unlink()
        (root / "data" / "setup.json").write_text(json.dumps({"started": date.today().isoformat(), **state}))
    return change


def just_installed(root: Path):
    """pacecraft as downloaded: no config.json and no data, so only the welcome page can be built."""
    for f in root.iterdir():
        shutil.rmtree(f) if f.is_dir() else f.unlink()


def runs_stop(days):
    """No run in the last `days` days."""
    def change(root: Path):
        cut = (date.today() - timedelta(days=days)).isoformat()
        for f in (root / "data" / "snapshots").glob("runs_*.json"):
            edit_json(f, lambda d: d.update(runs=[r for r in d["runs"] if r["start_local"][:10] < cut]))
    return change


def health_stops(days):
    """No HRV, resting HR or sleep in the last `days` days, nor a pull since."""
    def change(root: Path):
        cut = (date.today() - timedelta(days=days)).isoformat()
        for f in (root / "data" / "snapshots").glob("coros_*.json"):
            edit_json(f, lambda d: d.update(fetched=cut, days=[x for x in d["days"] if x["date"] < cut]))
    return change


def plan(fn):
    return lambda root: edit_json(root / "data" / "plan.json", fn)


RENAMED = {"base": "build", "10k": "Race prep"}  # a key with a space and a capital too: the schema allows any


def rename(p):
    for w in p["weeks"]:
        w["phase"] = RENAMED[w["phase"]]
    p["phases"] = {"build": {"name": "Build-up", "desc": "Easy running, more of it each week"},
                   "Race prep": {"name": "Race preparation", "desc": "One quality session a week"}}


def drop_phases(p):
    p.pop("phases")


def like(p):
    p["phases"]["build"]["like"], p["phases"]["Race prep"]["like"] = "base", "10k"


def legs(p):
    for w in p["weeks"]:
        w["legs"] = "light" if w.get("deload") else "heavy"


def leg_programme(p):
    """Two leg routines in the plan (plan.json → leg_routines), their sets × reps by phase and the programme's words."""
    p["leg_routines"] = [
        {"key": "legs-a", "short": "Legs A", "name": "Legs A · heavy", "when": "the hard day, evening",
         "ex": [["Squat (Barbell)", "4 × 4–6", "main lift"], ["Romanian Deadlift (Barbell)", "3 × 6–8", ""], ["Nordic Hamstring Curl", "2 × 4", "slow way down"]]},
        {"key": "legs-b", "short": "Legs B", "name": "Legs B · short", "when": "after an easy run",
         "ex": [["Pogo Hops", "2 × 10", "stiff ankles"], ["Standing Calf Raise", "3 × 12", ""]]}]
    p["leg_rx"] = {"base": {"sets": "3", "reps": "6–8", "rir": 3}, "10k": {"sets": "4", "reps": "4–6", "rir": 2}}
    p["legs_text"] = {"intro": "One heavy session on the hard day and one short one after an easy run.",
                      "phases": [["Base", "3 × 6–8", "Calves and hops", "Learn the lifts"], ["10K block", "4 × 4–6", "Jumps", "Nothing heavy in race week"]]}


def strength_plan(kind):
    """A new strength plan six weeks ago, from sports-plan's layout rule (docs/coaching.md → Strength plans), scheduled on the
    plan's weeks: "full" = 2 × full body (no gym days said), "upper_lower" = 4 days. The demo's quality day is Tuesday, the
    long run Sunday."""
    full = {"routines": [
        ["Full body A · heavy legs", "Tue PM, after the quality run, ~55'", [
            ["Squat (Barbell)", "3 × 4–6", "the phase's leg prescription"], ["Romanian Deadlift (Barbell)", "3 × 6–8", ""],
            ["Bench Press (Barbell)", "3 × 6–10", "1–3 in reserve"], ["Bent Over Row (Barbell)", "3 × 8–10", ""],
            ["Standing Calf Raise", "3 × 8–12", "slow, 3\" down"]]],
        ["Full body B · light legs", "Thu PM, ~45'", [
            ["Bulgarian Split Squat (Dumbbell)", "2 × 6–8", "3+ in reserve"], ["Overhead Press (Barbell)", "3 × 6–10", ""],
            ["Pull Up", "3 × 5–8", "at least as many sets as the presses"], ["Side Plank", "2 × 30\"", ""]]]],
        "schedule": {"tue": "full-body-a", "thu": "full-body-b"}, "legs": {"full-body-a": "heavy", "full-body-b": "light"},
        "week": ["Tue PM: full body A, heavy legs, after the quality run", "Thu PM: full body B, light legs (48 h+ before Sunday's long run)"],
        "summary": "2 × full body: no gym days given, so the default"}
    ul = {"routines": [
        ["Upper A", "Mon, ~45'", [["Bench Press (Barbell)", "3 × 6–10", ""], ["Bent Over Row (Barbell)", "3 × 8–10", ""], ["Lateral Raise (Dumbbell)", "2 × 12–15", ""]]],
        ["Lower A · heavy", "Tue PM, after the quality run", [["Squat (Barbell)", "3 × 4–6", ""], ["Romanian Deadlift (Barbell)", "3 × 6–8", ""], ["Standing Calf Raise", "3 × 8–12", ""]]],
        ["Lower B · light", "Thu PM", [["Bulgarian Split Squat (Dumbbell)", "2 × 6–8", ""], ["Nordic Hamstring Curl", "2 × 5", ""]]],
        ["Upper B", "Sat, ~45'", [["Overhead Press (Barbell)", "3 × 6–10", ""], ["Pull Up", "3 × 5–8", ""], ["Incline Bench Press (Dumbbell)", "2 × 8–12", ""]]]],
        "schedule": {"mon": "upper-a", "tue": "lower-a", "thu": "lower-b", "sat": "upper-b"}, "legs": {"lower-a": "heavy", "lower-b": "light"},
        "week": ["Mon: upper A", "Tue PM: lower A, heavy", "Thu PM: lower B, light", "Sat: upper B"],
        "summary": "Upper / lower, 4 days: the athlete has four gym days"}
    entry = {"full": full, "upper_lower": ul}[kind]

    def change(root: Path):
        def fn(sp):
            sp["plans"].append({"date": (date.today() - timedelta(weeks=6)).isoformat(), "priorities": ["injury-proofing", "health", "muscle"],
                                "rules": ["Leg work on the quality day (6 h+ after the run) or 48 h+ before the long run."],
                                "changes": ["New plan from the running plan's layout rule."], **entry})
            sp["order"] = [routine_key(r[0]) for r in entry["routines"]]
        edit_json(root / "data" / "strength_plans.json", fn)
    return change


def routine_key(name):  # as build/pages/common.py → routine_key
    return re.sub(r"[^a-z0-9]+", "-", name.split(" · ")[0].lower()).strip("-")


def many(p):
    p["phases"] = {f"p{i}": {"name": f"Phase number {i}", "desc": ""} for i in range(8)}
    for i, w in enumerate(p["weeks"]):
        w["phase"] = f"p{min(i, 7)}"


def unused(p):
    p["phases"]["taper"] = {"name": "Taper", "desc": "Less of everything"}


def comes_back(p):
    """base → 10k → base → 10k: the same phase in two blocks."""
    n = len(p["weeks"])
    for i, w in enumerate(p["weeks"]):
        w["phase"] = ("base", "10k")[4 * i // n % 2]


def this_week_is(label):
    """The current week marked as a taper or a recovery week, in a 10K block with its normal targets."""
    def change(root: Path):
        today = date.today()
        monday = (today - timedelta(days=today.weekday())).isoformat()

        def fn(p):
            week = next((w for w in p["weeks"] if w["start"] == monday), None)
            if not week:
                raise ValueError("the plan has no week for today")
            week["phase"], week["label"] = "10k", label
        edit_json(root / "data" / "plan.json", fn)
    return change


def easy_target(above: float):
    """This week's phase asks for `above` points more easy load than the demo athlete has."""
    def change(root: Path):
        share = {k: round(v) for k, v in json.loads((root / "data" / "load.json").read_text())["last_28d"]["share_pct"].items()}
        low, high, ana = share["low"] + above, share["high"], share["anaerobic"]

        def fn(p):
            p["load_targets"] = {"10k": {"low": [low, low + 15], "high": [max(high - 8, 0), high + 4], "anaerobic": [max(ana - 6, 0), ana + 2]}}
            for w in p["weeks"]:
                w["phase"] = "10k"
        edit_json(root / "data" / "plan.json", fn)
    return change


# ── the options ──────────────────────────────────────────────────────────────

# {option: (what it is, {answer: (what it means, changes)})}. Applied in this order.
OPTIONS = {
    "runs": ("Runs", {
        "year": ("a full year", ()),
        "none": ("none yet", (runs_kept(0),)),
        "1": ("the first one", (runs_kept(1),)),
        "3": ("three", (runs_kept(3),)),
        "8": ("eight", (runs_kept(8),)),
        "stopped": ("none in the last 90 days", (runs_stop(90),))}),
    "hr": ("Heart rate", {
        "all": ("on every run", ()),
        "some": ("on one run in three", (keep_hr(lambda i, n: (n - 1 - i) % 3 == 0), no_history)),
        "none": ("on no run", (keep_hr(lambda i, n: False), no_history))}),
    "health": ("Sleep and HRV", {
        "on": ("every night", ()),
        "off": ("no source for them", (no_health,)),
        "stopped": ("none in the last 90 days", (health_stops(90),))}),
    "gym": ("Gym", {
        "on": ("logged", ()),
        "empty": ("connected, no session yet", (no_gym,)),
        "off": ("no gym app", (no_gym_app,))}),
    "strength": ("Strength plan", {
        "own": ("push, legs and handstand, not scheduled", ()),
        "full": ("2 × full body on the plan's weeks", (strength_plan("full"),)),
        "upper_lower": ("upper / lower, 4 days", (strength_plan("upper_lower"),))}),
    "plan": ("Plan", {
        "now": ("under way", ()),
        "none": ("no plan, no goal race", (no_plan,)),
        "next": ("starts next week", (plan(plan_starts_next_week),)),
        "taper": ("this is a taper week", (this_week_is("taper"),)),
        "recovery": ("this is a recovery week", (this_week_is("recovery"),))}),
    "setup": ("Setup", {
        "done": ("finished", ()),
        "archive": ("waiting for the Strava archive", (setup(history={"source": "strava", "requested": date.today().isoformat()}),)),
        "started": ("just started", (setup(),))}),
    "units": ("Units", {
        "metric": ("km", ()),
        "imperial": ("miles", (units("imperial"),))}),
}


def picked(words) -> dict:
    """{option: answer} from "option=answer" words, without those that are the demo athlete's own; ValueError says what's wrong."""
    got = {}
    for word in words:
        k, _, v = word.partition("=")
        if k not in OPTIONS:
            raise ValueError(f"no option {k!r}: " + ", ".join(OPTIONS))
        if v not in OPTIONS[k][1]:
            raise ValueError(f"{k} can't be {v!r}: " + ", ".join(OPTIONS[k][1]))
        got[k] = v
    return {k: got[k] for k in OPTIONS if k in got and v_changes(k, got[k])}


def v_changes(option, answer) -> tuple:
    return OPTIONS[option][1][answer][1]


def options_help() -> str:
    return "\n".join(f"{k:7} {title}\n" + "\n".join(f"          {a:9} {what}{' (default)' if not ch else ''}" for a, (what, ch) in answers.items())
                     for k, (title, answers) in OPTIONS.items())


# ── making one ───────────────────────────────────────────────────────────────

def run(root: Path, script: str, *args):
    env = {k: v for k, v in os.environ.items() if k not in ("SPORTS_CONFIG", "STRAVA_EXPORT_DIR", "SPORTS_CACHE_DIR", "ACTIVITY_FILES_DIR")}
    r = subprocess.run([sys.executable, str((root.parent if script.startswith("demo/") else ENGINE) / script), *args], cwd=ENGINE / "build", env={**env, "SPORTS_ROOT": str(root)}, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def failure(script, err):
    """A crash in one line: the error and the engine line it came from."""
    lines = err.strip().splitlines() or ["no output"]
    where = [x.strip() for x in lines if x.strip().startswith("File ") and "build" in x]
    return f"{script}: {lines[-1]}" + (f" ({where[-1]})" if where else "")


class DemoError(Exception):
    """A demo athlete that can't be made; str() says why in a line."""


def fingerprint() -> str:
    """Today, and everything the base athlete is made with: another day or an edited engine makes a new one."""
    h = hashlib.sha256(date.today().isoformat().encode())
    for f in sorted([*ENGINE.glob("build/**/*.py"), *ENGINE.glob("build/**/*.json"), *ENGINE.glob("examples/**/*.*"), *ENGINE.glob("schemas/*.json"),
                     *(ENGINE / "demo" / n for n in ("make_demo.py", "config.json", "ATHLETE.md"))]):
        if "__pycache__" not in f.parts:
            h.update(str(f.relative_to(ENGINE)).encode() + f.read_bytes())
    return h.hexdigest()[:16]


def base_athlete() -> Path:
    """The demo athlete, pulled and built: made once (some seconds), then kept in demo/scenarios/.base/ while it's current."""
    home = SHOWN / ".base"
    place = home / fingerprint()
    if (place / "demo").exists():
        return place / "demo"
    home.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="making-", dir=home))
    try:
        for d in ("build", "examples", "schemas", "docs", "skills"):
            (tmp / d).symlink_to(ENGINE / d)
        demo = tmp / "demo"
        demo.mkdir()
        for f in ("make_demo.py", "config.json", "ATHLETE.md"):
            shutil.copy(ENGINE / "demo" / f, demo / f)
        for script in ("demo/make_demo.py", "build/refresh.py"):
            code, out, err = run(demo, script)
            if code:
                raise DemoError(f"the demo doesn't build: {failure(script, err)}\n{out[-500:]}")
        for old in home.iterdir():
            if old != tmp and not old.name.startswith("making-"):  # yesterday's, or an older engine's
                shutil.rmtree(old, ignore_errors=True)
        try:
            tmp.rename(place)
        except OSError:  # another run made the same one meanwhile
            if not (place / "demo").exists():
                raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return place / "demo"


def make(root: Path, changes) -> str:
    """The base athlete with `changes`, in root (replaced), measured and built. Returns what validate.py said."""
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(base_athlete(), root)
    edit_json(root / "config.json", lambda c: c.update(plugins=[str(ENGINE / "demo" / p) for p in c.get("plugins", [])]))  # root may be anywhere
    for f in root.glob("*.html"):
        f.unlink()
    for change in changes:
        try:
            change(root)
        except Exception as e:  # noqa: BLE001: e.g. a taper week in a plan that another change took away
            raise DemoError(f"these changes don't go together: {e or type(e).__name__}") from e
    if not (root / "config.json").exists():  # before setup: no other script runs yet
        code, _, err = run(root, "build/guide.py")
        if code:
            raise DemoError(failure("build/guide.py", err))
        return ""
    code, said, _ = run(root, "build/validate.py")
    if code:
        raise DemoError(f"validate.py: {said.strip()}")
    first = () if (root / "strava-export" / "activities.csv").exists() else ("build/import_files.py",)  # as refresh.py does
    for script in (*first, "build/metrics.py", "build/build.py"):
        code, _, err = run(root, script)
        if code:
            raise DemoError(failure(script, err))
    return said


def first_page(root: Path) -> str | None:
    """Where to start looking: the overview, or the welcome page before setup; None when nothing was built."""
    return next((p for p in ("index.html", "guide.html") if (root / p).exists()), None)
