"""Check that every page builds, and says nothing it can't know, when part of the data is missing or the plan is unusual.

    python3 check_pages.py               # every scenario; exit code 1 if anything fails
    python3 check_pages.py no_hr plan_   # only the scenarios whose names start like these
    python3 check_pages.py --show no_hr  # keep that one in demo/scenarios/no_hr/ and open it in the browser
    python3 check_pages.py --list        # the scenarios

Makes the demo athlete (demo/make_demo.py) in a temporary folder and, per scenario, a copy of it with one thing changed:
runs without heart rate (all, most, the latest), a source that only gives summaries, plans with their own phase names,
leg days without a prescription… Then it measures, builds and reads the pages. It touches no project of yours.

Run it after changing a page, metrics.py, phases.py or schemas/plan.json. A new way for data to be missing: add a
Scenario. It can't see how a page looks or whether a chart's script fails: --show it and look.
"""

import argparse
import gzip
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

sys.dont_write_bytecode = True
ENGINE = Path(__file__).resolve().parent.parent
SHOWN = ENGINE / "demo" / "scenarios"  # --show keeps its projects here (ignored by git)
PAGES = ("index", "plan", "strength", "reviews", "load", "recovery", "fitness", "races", "history")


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
    """Only the newest `keep` runs (0: none yet), and no past races, reviews or kept history that would know of others."""
    def change(root: Path):
        snaps = sorted((root / "data" / "snapshots").glob("runs_*.json"))
        newest = {r["id"] for r in sorted((r for f in snaps for r in json.loads(f.read_text())["runs"]), key=lambda r: r["start_local"])[-keep:]} if keep else set()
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


def no_plan(root: Path):
    edit_json(root / "data" / "plan.json", lambda p: p.update(weeks=[]))
    edit_json(root / "data" / "races.json", lambda r: r.update(goals=[]))


def plan_starts_next_week(p):
    nxt = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)
    for i, w in enumerate(p["weeks"]):
        w["start"] = (nxt + timedelta(weeks=i)).isoformat()


def setup(**state):
    """Setup under way, with no running history yet."""
    def change(root: Path):
        (root / "strava-export" / "activities.csv").unlink()
        (root / "data" / "setup.json").write_text(json.dumps({"started": date.today().isoformat(), **state}))
    return change


def data_stops(days):
    """Nothing recorded in the last `days` days (runs and health), no plan and no goal races."""
    def change(root: Path):
        cut = date.today() - timedelta(days=days)
        old = lambda iso: date.fromisoformat(iso[:10]) < cut
        snaps = root / "data" / "snapshots"
        for f in snaps.glob("runs_*.json"):
            edit_json(f, lambda d: d.update(runs=[r for r in d["runs"] if old(r["start_local"])]))
        for f in snaps.glob("coros_*.json"):
            edit_json(f, lambda d: d.update(fetched=cut.isoformat(), days=[x for x in d["days"] if old(x["date"])]))
        no_plan(root)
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
            week = next(w for w in p["weeks"] if w["start"] == monday)
            week["phase"], week["label"] = "10k", label
        edit_json(root / "data" / "plan.json", fn)
    return change


def easy_target(above: float):
    """This week's phase asks for `above` points more easy load than the demo athlete has."""
    def change(root: Path):
        share = json.loads((root / "data" / "load.json").read_text())["last_28d"]["share_pct"]["low"]

        def fn(p):
            p["load_targets"] = {"10k": {"low": [round(share + above, 1), 100], "high": [0, 100], "anaerobic": [0, 100]}}
            for w in p["weeks"]:
                w["phase"] = "10k"
        edit_json(root / "data" / "plan.json", fn)
    return change


# ── reading the pages ────────────────────────────────────────────────────────

@dataclass
class Built:
    """What a scenario built: the pages' visible text and the data files."""
    root: Path

    def text(self, page):
        t = re.sub(r"<(script|style)\b.*?</\1>", " ", (self.root / f"{page}.html").read_text(), flags=re.S)
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))

    def data(self, name):
        return json.loads((self.root / "data" / name).read_text())


def need(ok, problem):
    return [] if ok else [problem]


def sane(b: Built):
    """On every page of every scenario: no Python values leaking into the text."""
    return [f"{p}.html says {m.group(0)!r}" for p in PAGES if (b.root / f"{p}.html").exists() and (m := re.search(r"\b(nan|inf|None) ?(%|/km|bpm|ms\b)|\bnan\b|\bNone ·", b.text(p)))]


def no_load_verdict(b: Built):
    lb = b.data("load.json")
    return (need(lb["verdict"] is None and lb.get("reason") and not lb["advice"], f"load.json judges a mix without heart rate: {lb['verdict']}")
            + [f"{p}.html gives advice on load without heart rate" for p in ("index", "load") if "Too little easy running" in b.text(p)])


def no_hr_explained(b: Built):
    return [f"{p}.html doesn't say the runs have no heart rate" for p in ("load", "fitness") if "have no heart rate" not in b.text(p)]


def waiting_explained(b: Built):
    return [f"{p}.html doesn't say the data is on its way" for p in ("load", "fitness") if "Waiting for your heart-rate data" not in b.text(p)]


def recovery_stays(b: Built):
    return need(all(x in b.text("recovery") for x in ("Nightly HRV", "Sleep per night")), "recovery.html lost its HRV or sleep")


def few_activities(b: Built):
    last = b.data("load.json")["last_28d"]
    return need(last["low_sample"], f"runs without heart rate counted in the load balance: {last['activities']} activities")


def all_weeks(b: Built):
    """Every plan week has its row in the week-by-week tables, and every run of weeks in one phase its block."""
    weeks, page = b.data("plan.json")["weeks"], (b.root / "plan.html").read_text()
    rows, blocks = len(re.findall(r"<tr[^>]*><td>\d+ \w{3}", page)), len(re.findall(r'id="blk-[^" ]+"', page))
    used = sum(1 for i, w in enumerate(weeks) if not i or weeks[i - 1]["phase"] != w["phase"])
    return need(rows == len(weeks), f"plan.html shows {rows} of {len(weeks)} weeks") + need(blocks == used, f"plan.html has {blocks} blocks (valid ids), the plan {used}")


def easy_is(status):
    return lambda b: need((got := b.data("load.json")["last_28d"]["status"]["low"]) == status, f"load.json: low aerobic is {got}, not {status}")


def mix_shown_not_judged(b: Built):
    lb = b.data("load.json")
    return (need(lb["last_28d"]["share_pct"], "the load mix is gone") + need(lb["verdict"] is None and not lb["advice"] and not lb["last_28d"]["status"], f"the mix is judged: {lb['verdict']}")
            + says("load", "Load mix vs. the 10k block target", "target 50–65%", "No verdict for the last 28 days")(b) + says_not("load", "Too little easy running")(b))


def calendar_to_today(b: Built):
    """The calendar has every month from its first to the one after today's."""
    page = (b.root / "index.html").read_text()
    months = re.findall(r'class="calm" data-m="([\d-]+)"', page)
    y, m = date.today().year, date.today().month
    want = {f"{y}-{m:02}", f"{y + m // 12}-{m % 12 + 1:02}"}
    n = [int(x[:4]) * 12 + int(x[5:]) for x in months]
    asof = re.search(r'data-asof="([\d-]+)"', page).group(1)
    return (need(asof < (date.today() - timedelta(days=60)).isoformat(), f"the scenario still has data up to {asof}")
            + need(want <= set(months), f"index.html: the calendar ends in {months[-1]}")
            + need(n == list(range(n[0], n[-1] + 1)), "index.html: the calendar skips months"))


TILES = ("This week", "Easy runs really easy", "Pace at 150 bpm", "Load mix", "Readiness", "Sleep")


def tiles(waiting=(), shown=TILES):
    """The overview's tiles are `shown`, in that order, and `waiting` are the ones without a value."""
    def check(b: Built):
        grid = (b.root / "index.html").read_text().split('<h2>Pages</h2>')[0]
        got = [(re.sub(r"<[^>]+>", "", m.group(2)), bool(m.group(1))) for m in re.finditer(r'<div class="tile( wait)?"><div class="label">(.*?)</div>', grid)]
        return (need([n for n, _ in got] == list(shown), f"index.html shows the tiles {[n for n, _ in got]}")
                + need([n for n, w in got if w] == list(waiting), f"index.html: waiting tiles {[n for n, w in got if w]}, not {list(waiting)}"))
    return check


def says(page, *texts):
    return lambda b: [f"{page}.html doesn't say {t!r}" for t in texts if t not in b.text(page)]


def says_not(page, *texts):
    return lambda b: [f"{page}.html says {t!r}" for t in texts if t in b.text(page)]


# ── the scenarios ────────────────────────────────────────────────────────────

@dataclass
class Scenario:
    name: str
    changes: tuple = ()
    checks: tuple = ()
    warns: str = ""  # what validate.py must warn about


ASSUMED = "sets no load targets"
SCENARIOS = [
    Scenario("demo", checks=(all_weeks, says_not("load", ASSUMED))),
    Scenario("no_hr", (keep_hr(lambda i, n: False),), (no_load_verdict, no_hr_explained, recovery_stays)),
    Scenario("no_hr_new_athlete", (keep_hr(lambda i, n: False), no_history), (no_load_verdict, no_hr_explained, recovery_stays)),
    Scenario("no_hr_custom_plan", (keep_hr(lambda i, n: False), no_history, plan(rename)), (no_load_verdict, no_hr_explained, all_weeks, says("plan", "Race preparation"), says_not("plan", "– bpm")), warns="Race prep"),
    Scenario("no_streams", (no_streams, no_history), (no_load_verdict, waiting_explained, recovery_stays)),
    Scenario("few_hr", (keep_hr(lambda i, n: i % 60 == 0), no_history), (few_activities, recovery_stays)),
    Scenario("one_hr", (keep_hr(lambda i, n: i == n - 1),), (few_activities,)),
    Scenario("hr_stopped", (keep_hr(lambda i, n: i < n // 2),), (no_load_verdict,)),
    Scenario("plan_renamed", (plan(rename),), (all_weeks, says("load", ASSUMED)), warns="Race prep"),
    Scenario("plan_renamed_no_phases", (plan(rename), plan(drop_phases)), (all_weeks,), warns="Race prep"),
    Scenario("plan_like", (plan(rename), plan(like)), (all_weeks, says("load", "50–65%"), says_not("load", ASSUMED))),
    Scenario("plan_no_phases", (plan(drop_phases),), (all_weeks, says("plan", "10K block"))),
    Scenario("plan_unused_phase", (plan(unused),), (all_weeks, says_not("plan", "Less of everything"))),
    Scenario("plan_many_phases", (plan(many),), (all_weeks, says("plan", "Phase number 7")), warns="p7"),
    Scenario("plan_phase_comes_back", (plan(comes_back),), (all_weeks, says("plan", "Base (1 of 2)", "Base (2 of 2)", "10K block (2 of 2)"))),
    Scenario("load_just_outside", (easy_target(3),), (easy_is("ok"), says("load", "Balanced for"))),
    Scenario("load_well_outside", (easy_target(10),), (easy_is("short"), says("load", "Too little easy running"))),
    Scenario("load_taper", (this_week_is("taper"),), (mix_shown_not_judged, says("load", "This is a taper week"), says("index", "taper week: not judged"))),
    Scenario("load_recovery", (this_week_is("recovery"),), (mix_shown_not_judged, says("load", "This is a recovery week"))),
    Scenario("calendar_no_recent_data", (data_stops(90),), (calendar_to_today,)),
    Scenario("no_runs_plan_ahead", (runs_kept(0), plan(plan_starts_next_week)), (all_weeks, tiles(TILES[:4]), says("index", "No runs yet", "Next up:", "first run on", "needs 8 steady runs"), says("fitness", "No runs yet"), says("history", "No runs yet"), says("races", "Winter 10K", "No runs yet"), says_not("races", "Nothing to show yet"))),
    Scenario("no_runs_plan_started", (runs_kept(0),), (all_weeks, tiles(TILES[1:4]), says("index", "No runs yet", "Next up:"))),
    Scenario("no_runs_archive_coming", (runs_kept(0), plan(plan_starts_next_week), setup(history={"source": "strava", "requested": date.today().isoformat()})),
             (tiles(TILES[:4]), says("index", "Your runs are on their way", "arrives with your archive"))),
    Scenario("no_runs_gym_only", (runs_kept(0), no_plan, setup(history={"source": "none"})),
             (tiles(shown=TILES[4:]), says_not("index", "No runs yet", "Nothing here yet", "Weekly km"), says("fitness", "fills in once you record some runs"), says("guide", "Not needed while you only train in the gym"))),
    Scenario("no_runs_nothing", (runs_kept(0), no_plan, no_gym, no_health, setup()), (tiles(TILES), says("index", "Nothing here yet", "Continue setup"))),
    Scenario("first_run_phone_only", (runs_kept(1), keep_hr(lambda i, n: False), no_health, no_gym), (tiles(TILES[1:]), says("index", "needs a run with heart rate", "needs a watch that measures HRV"), says_not("index", "No runs yet"))),
    Scenario("first_run_with_watch", (runs_kept(1),), (tiles(TILES[2:3]), says("index", "few activities", "7 more steady runs with heart rate to go"), says_not("index", "No runs yet"))),
    Scenario("eight_runs", (runs_kept(8),), (tiles(),)),
    Scenario("plan_legs_no_rx", (plan(legs),), (all_weeks, says("plan", "A (PM): heavy"), says_not("plan", "RIR table →"))),
    Scenario("plan_legs_renamed", (plan(rename), plan(legs)), (all_weeks, says("plan", "A (PM): heavy")), warns="Race prep"),
]


def run(root: Path, script: str, *args):
    env = {k: v for k, v in os.environ.items() if k not in ("SPORTS_CONFIG", "STRAVA_EXPORT_DIR", "SPORTS_CACHE_DIR", "ACTIVITY_FILES_DIR")}
    r = subprocess.run([sys.executable, str((root.parent if script.startswith("demo/") else ENGINE) / script), *args], cwd=ENGINE / "build", env={**env, "SPORTS_ROOT": str(root)}, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def failure(script, err):
    """A crash in one line: the error and the engine line it came from."""
    lines = err.strip().splitlines() or ["no output"]
    where = [x.strip() for x in lines if x.strip().startswith("File ") and "build" in x]
    return f"{script}: {lines[-1]}" + (f" ({where[-1]})" if where else "")


def check(demo: Path, s: Scenario, root: Path):
    """Make scenario s in root, build it and return what's wrong with it."""
    shutil.copytree(demo, root)
    edit_json(root / "config.json", lambda c: c.update(plugins=[str(ENGINE / "demo" / p) for p in c.get("plugins", [])]))  # root may be anywhere
    for f in root.glob("*.html"):
        f.unlink()
    for change in s.changes:
        change(root)
    code, out, err = run(root, "build/validate.py")
    if code:
        return [f"validate.py: {out.strip()}"]
    fails = need(("⚠" in out) == bool(s.warns) and s.warns in out, f"validate.py should warn about {s.warns!r}, said: {out.strip()}")
    first = () if (root / "strava-export" / "activities.csv").exists() else ("build/import_files.py",)  # as refresh.py does
    for script in (*first, "build/metrics.py", "build/build.py"):
        code, out, err = run(root, script)
        if code:
            return fails + [failure(script, err)]
    built = Built(root)
    return fails + [f for c in (sane, *s.checks) for f in c(built)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="only the scenarios whose names start like these")
    ap.add_argument("--show", metavar="NAME", choices=[s.name for s in SCENARIOS], help="keep one scenario's pages and open them")
    ap.add_argument("--list", action="store_true", help="list the scenarios")
    args = ap.parse_args()
    if args.list:
        print("\n".join(s.name for s in SCENARIOS))
        return
    wanted = [s for s in SCENARIOS if (s.name == args.show if args.show else not args.names or s.name.startswith(tuple(args.names)))]
    if not wanted:
        sys.exit("no scenario starts like that (--list shows them)")
    tmp = Path(tempfile.mkdtemp(prefix="pacecraft-pages-"))
    n_bad = 0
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
                sys.exit(f"the demo doesn't build: {failure(script, err)}\n{out[-500:]}")
        for s in wanted:
            root = (SHOWN if args.show else tmp / "scenarios") / s.name
            if args.show:
                shutil.rmtree(root, ignore_errors=True)
            fails = check(demo, s, root)
            n_bad += bool(fails)
            print(f"{'✗' if fails else '✓'} {s.name}" + "".join(f"\n    {f}" for f in fails), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"pages: {len(wanted)} scenarios: {'ok' if not n_bad else f'{n_bad} failing'}")
    if args.show and (SHOWN / args.show / "index.html").exists():
        print(f"pages in {SHOWN / args.show}")
        run(SHOWN / args.show, "build/open_page.py", "index.html")
    sys.exit(1 if n_bad else 0)


if __name__ == "__main__":
    main()
