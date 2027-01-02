"""Check that every page builds, and says nothing it can't know, when part of the data is missing or the plan is unusual.

    python3 check_pages.py               # every scenario; exit code 1 if anything fails
    python3 check_pages.py no_hr plan_   # only the scenarios whose names start like these
    python3 check_pages.py --show no_hr  # keep that one in demo/scenarios/no_hr/ and open it in the browser
    python3 check_pages.py --with runs=1 hr=none   # an athlete of your own from the options (--help lists them), opened too
    python3 check_pages.py --list        # the scenarios

Takes the demo athlete (demo/make_demo.py) and, per scenario, makes a copy with something changed (demo/athletes.py):
runs without heart rate (all, most, the latest), a source that only gives summaries, plans with their own phase names,
leg days without a prescription… Then it measures, builds and reads the pages. It touches no project of yours.

Run it after changing a page, metrics.py, phases.py or schemas/plan.json. A new way for data to be missing: add a
Scenario. It can't see how a page looks or whether a chart's script fails: --show it and look.
"""

import argparse
import html
import json
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "demo"))
from athletes import (SHOWN, DemoError, comes_back, drop_phases, easy_target, first_leg_day_skipped, first_page, just_installed, keep_hr, leg_programme, legs, light_leg_day, like, make, many, other_sports,  # noqa: E402
                      no_history, no_observations, no_streams, options_help, picked, plan, rename, run, runs_stop, setup, unused, v_changes)

PAGES = ("index", "plan", "strength", "reviews", "load", "recovery", "fitness", "races", "history")


# ── reading the pages ────────────────────────────────────────────────────────

@dataclass
class Built:
    """What a scenario built: the pages' visible text and the data files."""
    root: Path

    def text(self, page):
        """The page's visible text; "" when the page isn't built."""
        if not (self.root / f"{page}.html").exists():
            return ""
        t = re.sub(r"<(script|style)\b.*?</\1>", " ", (self.root / f"{page}.html").read_text(), flags=re.S)
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))

    def data(self, name):
        return json.loads((self.root / "data" / name).read_text())


def need(ok, problem):
    return [] if ok else [problem]


def sane(b: Built):
    """On every page of every scenario: no Python values leaking into the text."""
    return [f"{p}.html says {m.group(0)!r}" for p in PAGES if (b.root / f"{p}.html").exists() and (m := re.search(r"\b(nan|inf|None) ?(%|/km|bpm|ms\b)|\bnan\b|\bNone ·", b.text(p)))]


def links_ok(b: Built):
    """On every page of every scenario: no link to a page that wasn't built (a page left out for want of data)."""
    return [f"{p}.html links to {t}, which isn't built" for p in (*PAGES, "guide") if (b.root / f"{p}.html").exists()
            for t in sorted(set(re.findall(r'href="([a-z_]+\.html)', (b.root / f"{p}.html").read_text()))) if not (b.root / t).exists()]


def calendar_ok(b: Built):
    """On every page of every scenario: with a plan, assets/plan.ics is there and well formed (RFC 5545: CRLF, lines of at most 75
    octets, every event closed, unique UIDs); without one, there is none (calendar_sync.py)."""
    f, plan = b.root / "assets" / "plan.ics", b.root / "data" / "plan.json"
    has_plan = plan.exists() and json.loads(plan.read_text()).get("weeks")
    if not has_plan:
        return need(not f.exists(), "assets/plan.ics is written without a plan")
    if not f.exists():
        return ["assets/plan.ics isn't written"]
    raw = f.read_bytes()
    lines = raw.split(b"\r\n")
    uids = [x for x in lines if x.startswith(b"UID:")]
    return (need(raw.endswith(b"\r\n") and b"\n" not in raw.replace(b"\r\n", b""), "assets/plan.ics has lines not ended by CRLF")
            + need(max(map(len, lines)) <= 75, "assets/plan.ics has a line over 75 octets")
            + need(raw.count(b"BEGIN:VEVENT") == raw.count(b"END:VEVENT") == len(uids) > 0, "assets/plan.ics has no events, or one not closed")
            + need(len(set(uids)) == len(uids), "assets/plan.ics has the same UID twice"))


def calendar_says(*titles):
    """Event titles in assets/plan.ics (unfolded)."""
    def check(b: Built):
        f = b.root / "assets" / "plan.ics"
        txt = f.read_bytes().replace(b"\r\n ", b"").replace(b"\r\n", b"\n").decode() if f.exists() else ""
        got = re.findall(r"^SUMMARY:(.*)$", txt, re.M)
        return [f"assets/plan.ics has no event titled like {t!r}" for t in titles if not any(re.search(t, g) for g in got)]
    return check


def no_empty_tables(b: Built):
    """On every page of every scenario: no table with only its header row (a section with nothing yet waits: common.section)."""
    out = []
    for p in PAGES:
        if (b.root / f"{p}.html").exists():
            parts = re.split(r"<h[234][^>]*>(.*?)</h[234]>", (b.root / f"{p}.html").read_text(), flags=re.S)
            out += [f"{p}.html has a table with no rows under “{re.sub(r'<[^>]+>', '', parts[k - 1]).strip()}”"
                    for k in range(2, len(parts), 2) if "<tbody></tbody>" in parts[k]]
    return out


def later(page, *titles):
    """These sections of the page wait for data: listed under "Later on this page", their own heading not on the page."""
    def check(b: Built):
        f = b.root / f"{page}.html"
        if not f.exists():
            return [f"{page}.html isn't built"]
        raw = f.read_text()
        block = raw[raw.find('id="later"'):] if 'id="later"' in raw else ""
        return ([f"{page}.html doesn't list {t!r} under Later on this page" for t in titles if f"<b>{html.escape(t, quote=False)}</b>" not in block]
                + [f"{page}.html still shows the section {t!r}" for t in titles if re.search(rf"<h[23][^>]*>{re.escape(html.escape(t, quote=False))}</h[23]>", raw)])
    return check


def page_data(b: Built, page):
    """The page's DATA object (template.page), {} when the page isn't built."""
    f = b.root / f"{page}.html"
    m = re.search(r"<script>const DATA=(.*?);</script>", f.read_text(), re.S) if f.exists() else None
    return json.loads(m.group(1)) if m else {}


def short_axes(b: Built):
    """A history of days: the time charts span their minimum (8 weeks, 3 months), not their usual window."""
    load, hist = page_data(b, "load"), page_data(b, "history")
    got = {"load weekly": len(load.get("lwk", {}).get("cats", [])), "load monthly": len(load.get("lmo", {}).get("cats", [])),
           "load zones": len(load.get("months", [])), "history monthly": len(hist.get("monthly", []))}
    want = {"load weekly": 8, "load monthly": 3, "load zones": 3, "history monthly": 3}
    return [f"{k} spans {got[k]} columns, not {want[k]}" for k in want if got[k] != want[k]]


def tabs(page, *keys):
    """The page's tabs, in this order."""
    def check(b: Built):
        got = re.findall(r'<button data-tab="([^"]+)"', (b.root / f"{page}.html").read_text()) if (b.root / f"{page}.html").exists() else []
        return need(got == list(keys), f"{page}.html has the tabs {got}, not {list(keys)}")
    return check


def left_out(*pages, why=None):
    """These pages aren't built (nor in the header), and the overview says why when `why` is given."""
    return lambda b: ([f"{p}.html is built" for p in pages if (b.root / f"{p}.html").exists()]
                      + (says("index", f"Not shown yet: {why}")(b) if why else []))


def no_load_verdict(b: Built):
    lb = b.data("load.json")
    return (need(lb["verdict"] is None and lb.get("reason") and not lb["advice"], f"load.json judges a mix without heart rate: {lb['verdict']}")
            + [f"{p}.html gives advice on load without heart rate" for p in ("index", "load") if "Too little easy running" in b.text(p)])


def no_hr_left_out(b: Built):
    """A year of runs with their files, none with heart rate: Load and Fitness can't fill, so they're left out."""
    return left_out("load", "fitness", why="Fitness and Load (with your first run with heart rate)")(b)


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
    rows, phone, blocks = len(re.findall(r"<tr[^>]*><td>\d+ \w{3}", page)), page.count('<div class="pw" '), len(re.findall(r'id="blk-[^" ]+"', page))
    used = sum(1 for i, w in enumerate(weeks) if not i or weeks[i - 1]["phase"] != w["phase"])
    return need(rows == len(weeks), f"plan.html shows {rows} of {len(weeks)} weeks") + need(phone == len(weeks), f"plan.html on a phone has {phone} of {len(weeks)} weeks") + need(blocks == used, f"plan.html has {blocks} blocks (valid ids), the plan {used}")


def easy_is(status):
    return lambda b: need((got := b.data("load.json")["last_28d"]["status"]["low"]) == status, f"load.json: low aerobic is {got}, not {status}")


def mix_shown_not_judged(b: Built):
    lb = b.data("load.json")
    return (need(lb["last_28d"]["share_pct"], "the load mix is gone") + need(lb["verdict"] is None and not lb["advice"] and not lb["last_28d"]["status"], f"the mix is judged: {lb['verdict']}")
            + says("load", "Load mix vs. the 10k block target", "target 50–65%", "No verdict for the last 28 days")(b) + says_not("load", "Too little easy running")(b))


def light_legs_count(b: Built):
    """A light leg day inside a longer workout still ticks off the plan's leg day."""
    s = [x for x in b.data("strength.json")["sessions"] if x["id"] == "light-leg-b"]
    return need(s and s[0]["leg"], f"the light Leg B isn't a leg session: {s and (s[0]['leg_sets'], s[0]['sets'])}")


def legs_on_their_day(b: Built):
    """The leg session done on its planned day is that day's; the one skipped before it is the missed one."""
    monday = date.today() - timedelta(days=date.today().weekday() + 7)
    page, out = (b.root / "index.html").read_text(), []
    for i, want in ((1, "miss"), (3, "done")):
        k = (monday + timedelta(days=i)).isoformat()
        cell = re.search(rf'data-k="{k}">.*?</button>', page, re.S)
        got = re.findall(r'class="ci legs (\w+)', cell.group(0)) if cell else None
        out += need(got == [want], f"index.html: the leg day of {k} is {got}, not {want}")
    return out + need(not re.search(r"Legs · 6 sets</span><span class=\"miss\">no leg session", (b.root / "plan.html").read_text()),
                      "plan.html: the day the legs were done says no leg session")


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


def v150_line_ends_now(b: Built):
    """On every page of every scenario: the overview's pace-at-the-reference-HR line ends on the tile's value (also with no run on the last day)."""
    line, raw = page_data(b, "index").get("vr") or [], (b.root / "index.html").read_text() if (b.root / "index.html").exists() else ""
    tile = re.search(r'>Pace at \d+ bpm(?:</span>)?</div><div class="value">(\d+:\d\d)', raw)
    if not line or not tile:
        return []
    if max(b.data("v150_weekly.json")) > datetime.fromtimestamp(line[-1]["x"] / 1000).date().isoformat():
        return []  # a kept history that goes on after the data (runs taken away from the demo): the tile shows its last week
    s = round(line[-1]["y"])  # half to even, as pace() does
    return need(f"{s // 60}:{s % 60:02d}" == tile.group(1), f"index.html: the pace tile says {tile.group(1)}, its line ends at {s // 60}:{s % 60:02d}")


def run_pages(b: Built):
    """On every page of every scenario: each run and goal race has its data file (assets/runs/), links to runs lead to one, and
    no Python values leak into their text."""
    if not (b.root / "run.html").exists():
        return []
    files = {f.stem: json.loads(f"[{f.read_text().strip()[4:-1]}]")[1] for f in (b.root / "assets" / "runs").glob("*.js")}
    races = b.data("races.json") if (b.root / "data" / "races.json").exists() else {}
    want = {r["id"] for r in b.data("runs.json")["runs"]} | {f'race-{g["date"]}' for g in races.get("goals", [])}
    docs = {i: d["html"] for i, d in files.items() if isinstance(d, dict)}
    linked = {i for h in [*docs.values(), *((b.root / f"{p}.html").read_text() for p in PAGES if (b.root / f"{p}.html").exists())] for i in re.findall(r"run\.html#([\w-]+)", h)}
    spans = [i for i, h in docs.items() if (files[i].get("s") and any(float(x) > files[i]["s"][-1][0] + 0.2 for x in re.findall(r'data-x="[\d.]+,([\d.]+)"', h)))]
    leaks = [i for i, h in docs.items() if re.search(r"\bNone\b|\bnan\b", re.sub(r"<[^>]+>", " ", h))]
    return (need(set(files) == want, f"assets/runs: missing {sorted(want - set(files))[:3]}, extra {sorted(set(files) - want)[:3]}")
            + need(linked <= set(files), f"links to runs without a page: {sorted(linked - set(files))[:3]}") + need(not leaks, f"assets/runs/{leaks[:3]} show Python values")
            + need(not spans, f"assets/runs/{spans[:3]}: table rows past the end of the charts"))


def race_filters(b: Built):
    """All races: every filter leaves as many races as it says."""
    f = b.root / "races.html"
    h = f.read_text() if f.exists() else ""
    rows = re.findall(r'<tr data-rf="([^"]*)"', h)
    return [f"races.html: the filter {k!r} says {n}" for k, n in re.findall(r'<button [^>]*data-rf="([^"]*)"[^>]*>[^<]*<small>(\d+)<', h)
            if int(n) != (sum(k in r.split() for r in rows) if k else len(rows))]


RACE_RUN = ((date.today() - timedelta(weeks=9)).isoformat(), "Autumn 10K")  # the demo's last race (make_demo.py → RACES)


def goal_raced(root: Path):
    """The demo's last race gets the goal it had: a per-km plan with time for the crowd in km 1, run faster than that."""
    f = root / "data" / "races.json"
    doc = json.loads(f.read_text())
    rows = [[str(k), "5:30" if k == 1 else "4:58", "≤ 190"] for k in range(1, 11)]
    doc["goals"].append({"date": RACE_RUN[0], "race": RACE_RUN[1], "distance_km": 10, "status": "done", "target": "49:30–50:30 (B)", "summary": "Even pace.",
                         "plan": "Even pace once the road clears.", "splits": {"head": ["km", "B", "HR"], "rows": rows, "allowance": {"1": "crowd at the start"}}})
    f.write_text(json.dumps(doc, ensure_ascii=False))


def race_repeated(root: Path):
    """Six of the demo's 10 km runs become the same race: more editions than the chart draws besides the page's own."""
    runs = [r for r in json.loads((root / "data" / "runs.json").read_text())["runs"] if 9550 < r["distance"] < 10450 and r["type"] != "race"]
    f = root / "data" / "races.json"
    doc = json.loads(f.read_text())
    doc["races"] += [
        {"id": r["id"], "date": r["start_local"][:10], "name": "10K Park Run Classic", "label_km": 10.0, "official_time": None, "kind": "road",
         "use_in_model": False, "note": "", "confirmed": True} for r in runs[-6:]]
    f.write_text(json.dumps(doc, ensure_ascii=False))


def race_pages(b: Built):
    """Every race page: its sections in the same order, and the chart of every edition has the race itself when its kms are known."""
    f, out = b.root / "data" / "races.json", []
    for rc in json.loads(f.read_text())["races"] if f.exists() else []:
        js = b.root / "assets" / "runs" / f'{rc["id"]}.js'
        if not js.exists():
            continue
        d = json.loads(f"[{js.read_text().strip()[4:-1]}]")[1]
        h2 = [t for t in re.findall(r"<h2>(.*?)</h2>", d["html"]) if t in RACE_SECTIONS]
        out += need(h2 == [t for t in RACE_SECTIONS if t in h2], f"assets/runs/{rc['id']}: sections {h2}")
        out += need(("The road here" in d["html"]) == ("Before the race" in h2) or "That morning" in d["html"] or "The race plan" in d["html"],
                    f"assets/runs/{rc['id']}: the weeks before aren't under Before the race")
        if d.get("ed") and "line up with the signs" in d["html"]:
            out += need(sum(e["this"] for e in d["ed"]) == 1, f"assets/runs/{rc['id']}: the chart of every edition leaves this race out")
    return out


RACE_SECTIONS = ("The race", "Every edition", "Before the race")


def six_editions(b: Built):
    """The scenario has what it's for: an edition older than the latest three, drawn with them."""
    docs = [json.loads(f"[{f.read_text().strip()[4:-1]}]")[1] for f in (b.root / "assets" / "runs").glob("*.js")]
    return need(any(len(d.get("ed") or []) == 4 and d["ed"][-1]["this"] for d in docs if isinstance(d, dict)), "no race page draws an older edition with the latest three")


def rated_race(b: Built):
    """A goal race that's been run, 30 s faster than planned in the km with time for the crowd: free there, and its page has the plan, the
    rating and the result."""
    rid = json.loads(f"[{(b.root / 'assets' / 'runs' / f'race-{RACE_RUN[0]}.js').read_text().strip()[4:-1]}]")[1]
    if not isinstance(rid, str):
        return ["the race that's been run still shows the page before it"]
    h = json.loads(f"[{(b.root / 'assets' / 'runs' / f'{rid}.js').read_text().strip()[4:-1]}]")[1]["html"]
    return [f"the race page doesn't have {t!r}" for t in ("Race rating", "Plan B", "crowd at the start", "the plan left time for it", ">free<", "Points", "Ahead or behind", "The race plan") if t not in h]


def only_guide(b: Built):
    return [f"{p}.html exists before setup" for p in PAGES if (b.root / f"{p}.html").exists()]


def says(page, *texts):
    return lambda b: ([f"{page}.html doesn't say {t!r}" for t in texts if t not in b.text(page)] if (b.root / f"{page}.html").exists()
                      else [f"{page}.html isn't built"])


def says_not(page, *texts):
    return lambda b: [f"{page}.html says {t!r}" for t in texts if (b.root / f"{page}.html").exists() and t in b.text(page)]


# ── the scenarios ────────────────────────────────────────────────────────────

@dataclass
class Scenario:
    name: str
    title: str  # for people: --list and the studio
    about: str = ""  # what the title leaves out
    changes: tuple = ()
    checks: tuple = ()
    warns: str | None = ""  # what validate.py must warn about ("": nothing; None: not checked)
    options: str | None = None  # the athlete as options of --with, when they can say it ("": the full demo); their changes come first

    def __post_init__(self):
        if self.options:
            self.changes = (*(c for k, v in picked(self.options.split()).items() for c in v_changes(k, v)), *self.changes)


ASSUMED = "sets no load targets"
# From the least the athlete has to the most, then the odd plans: the order of --list and of the index of demo/studio.py.
GROUPS = [
    ("Getting started", "No runs yet.", [
        Scenario("just_installed", "Just installed", "Nothing done yet: only the welcome page is there.", (just_installed,), (says("guide", "Welcome", "0 of 7 steps done"), only_guide)),
        Scenario("no_runs_nothing", "Setup started", "Nothing connected, no data.", options="runs=none health=off gym=off plan=none setup=started", checks=(tiles(TILES), says("index", "Nothing here yet", "Continue setup"))),
        Scenario("no_runs_archive_coming", "Waiting for the Strava archive", "Asked for it; the plan starts next week.", options="runs=none plan=next setup=archive", checks=(tiles(TILES[:4]), says("index", "Your runs are on their way", "arrives with your archive"))),
        Scenario("no_runs_gym_only", "Only trains in the gym", "No runs and none planned.", options="runs=none plan=none setup=started", checks=(tiles(shown=TILES[4:]), says_not("index", "No runs yet", "Nothing here yet", "Weekly km"), says("fitness", "fills in once you record some runs"), says("guide", "Not needed while you only train in the gym"))),
        Scenario("no_runs_plan_ahead", "A plan that starts next week", "", options="runs=none plan=next", checks=(all_weeks, tiles(TILES[:4]), says("index", "No runs yet", "Next up:", "first run on", "needs 8 steady runs"), says("fitness", "No runs yet"), says("history", "No runs yet"), says("races", "Winter 10K", "No runs yet"), says_not("races", "Nothing to show yet"))),
        Scenario("no_runs_plan_started", "The plan has started", "And no run done yet.", options="runs=none", checks=(all_weeks, tiles(TILES[1:4]), says("index", "No runs yet", "Next up:"))),
    ]),
    ("First runs", "The pages filling in.", [
        Scenario("first_run_phone_only", "First run, phone only", "No heart rate, sleep or gym.", options="runs=1 hr=none health=off gym=off", checks=(no_hr_explained, tiles(TILES[1:]), says("index", "needs a run with heart rate", "needs a watch that measures HRV"), says_not("index", "No runs yet"),
                         later("races", "All races", "10K times", "Half-marathon times", "Build-ups before long races", "Trail races"), says_not("history", "Breaks"))),
        Scenario("first_run_with_watch", "First run, with a watch", "", options="runs=1", checks=(tiles(TILES[2:3]), says("index", "few activities", "7 more steady runs with heart rate to go"), says_not("index", "No runs yet"),
                         later("races", "All races", "10K times", "Half-marathon times", "Build-ups before long races", "Trail races"), says("fitness", "No steady run of 55 min or more yet"),
                         short_axes, later("history", "Weekly distance", "Monthly distance"), says("history", "A chart per season or year starts with your second one"), says_not("load", "shows whether the last year is new"))),
        Scenario("eight_runs", "Eight runs", "The first with a value on every tile.", options="runs=8", checks=(tiles(),)),
        Scenario("eight_runs_phone_only", "Eight runs, phone only", "No heart rate yet, so no Load or Fitness page.", options="runs=8 hr=none health=off gym=off",
                 checks=(no_hr_left_out, left_out("strength", "recovery"), says_not("index", "Strength ("))),
        Scenario("gym_connected_no_session", "Gym app connected, no session yet", "The routines are already on Plan → Gym.", options="gym=empty",
                 checks=(left_out("strength", why="Strength (with your first gym session)"), says("plan", "Routines · since"))),
        Scenario("gym_no_app", "No gym app, routines in the plan", "Plan → Gym only, no Strength page.", options="gym=off",
                 checks=(left_out("strength"), says("plan", "Routines · since"), says_not("plan", "What you did in the gym"))),
        Scenario("no_plan_gym_routines", "No running plan, gym routines", "", options="plan=none gym=off", checks=(says("plan", "No plan yet", "Routines · since"),)),
        Scenario("nothing_to_review", "No plan, no review, no observation", "", (no_observations,), options="runs=8 plan=none",
                 checks=(left_out("reviews", why="Reviews (with your first plan, review or observation)"),)),
    ]),
    ("Something missing", "A year of runs, but part of the data isn't there.", [
        Scenario("no_streams", "Only summaries", "The detailed files of the runs haven't arrived.", (no_streams, no_history), (no_load_verdict, waiting_explained, recovery_stays)),
        Scenario("no_hr_new_athlete", "No heart rate, new athlete", "Nor any earlier fitness history.", options="hr=none", checks=(no_load_verdict, no_hr_left_out, recovery_stays)),
        Scenario("no_hr", "No heart rate any more", "With the fitness history from before.", (keep_hr(lambda i, n: False),), (no_load_verdict, no_hr_left_out, recovery_stays)),
        Scenario("one_hr", "Heart rate on the last run only", "", (keep_hr(lambda i, n: i == n - 1),), (few_activities,)),
        Scenario("few_hr", "Heart rate on a few runs", "One in sixty.", (keep_hr(lambda i, n: i % 60 == 0), no_history), (few_activities, recovery_stays)),
        Scenario("hr_stopped", "Heart rate stopped halfway", "The last six months have none.", (keep_hr(lambda i, n: i < n // 2),), (no_load_verdict,)),
        Scenario("calendar_no_recent_data", "Nothing for 90 days", "No runs or health data since, no plan.", options="runs=stopped health=stopped plan=none", checks=(calendar_to_today,)),
    ]),
    ("Everything in place", "A year of data and a plan under way.", [
        Scenario("race_rated", "A goal race that has been run", "With a per-km plan that left time for the crowd in km 1.", (goal_raced,), (rated_race,), warns=None),
        Scenario("race_many_editions", "The same race six times", "An old edition's page draws it next to the latest three.", (race_repeated,), (six_editions,), warns=None),
        Scenario("demo", "The full demo", "", options="", checks=(all_weeks, says_not("load", ASSUMED), says("plan", "Routines · since", "What you did in the gym"),
                                                                 says("strength", "Plan → Gym"), says_not("strength", "Priorities, in order", "Leg days"),
                                                                 later("races", "Trail races"), later("strength", "Heart rate, rest and load per session"),
                                                                 says("history", "No break of 3+ weeks since your first run"), says("strength", "No break of 21+ days since"),
                                                                 calendar_says(r"^✓ ⚡ CV 6x800m · \d+\.\d km · \d:\d\d/km$", r"^✗ 🏃 Easy \d+'$", r"^🏃 Long Easy \d+km$",
                                                                               r"^🏁 Winter 10K$", r"^✓ 🏋 "), says("plan", "Download the plan for your calendar app"))),
        Scenario("runs_paused", "No run for 10 days", "The watch still syncs: the pace line runs on to today.", (runs_stop(10),),
                 (lambda b: need(page_data(b, "index")["vr"][-1]["x"] > page_data(b, "index")["v"][-1]["x"], "index.html: the pace line stops at the last run"),)),
        Scenario("load_just_outside", "Easy running just under target", "Within the margin: said, but no warning.", (easy_target(3),), (easy_is("near_short"), says("load", "Close to target, low aerobic a little low", "nothing to change"), says("index", "28 days · close to target"), says_not("load", "Balanced for", "Too little easy running"))),
        Scenario("load_well_outside", "Easy running well under target", "The load advice shows.", (easy_target(10),), (easy_is("short"), says("load", "Too little easy running"), says_not("index", "close to target"))),
        Scenario("load_taper", "Taper week", "The load mix isn't judged.", options="plan=taper", checks=(mix_shown_not_judged, says("load", "This is a taper week"), says("index", "taper week: not judged"))),
        Scenario("load_recovery", "Recovery week", "The load mix isn't judged.", options="plan=recovery", checks=(mix_shown_not_judged, says("load", "This is a recovery week"))),
    ]),
    ("Unusual plans", "Plans the athlete or the agent wrote their own way.", [
        Scenario("plan_no_phases", "No phase names", "The built-in ones are used.", (plan(drop_phases),), (all_weeks, says("plan", "10K block"))),
        Scenario("plan_unused_phase", "A phase no week uses", "", (plan(unused),), (all_weeks, says_not("plan", "Less of everything"))),
        Scenario("plan_leg_programme", "A leg programme", "Its routines and phases on Plan → Gym, the leg days on Strength.", (plan(leg_programme), plan(legs)),
                 (all_weeks, says("plan", "The leg programme", "Legs A", "A by phase", "Through the season", "routine →"), says("index", "routine →"),
                  says("strength", "Leg days", "Your leg days"))),
        Scenario("plan_leg_programme_no_app", "A leg programme, no gym app", "", (plan(leg_programme),), options="gym=off",
                 checks=(left_out("strength"), says("plan", "The leg programme", "Legs B"), says_not("plan", "leg days ("))),
        Scenario("strength_full_body", "A full-body strength plan", "Two scheduled sessions a week on the plan and the calendar, heavy and light legs.",
                 options="strength=full", checks=(all_weeks, says("plan", "Full body A", "legs heavy", "Full body B", "legs light", "Priorities, in order", "gym or leg session"),
                                                   says("index", "Full body A", "Gy gym (the strength plan)"), says_not("plan", "Full body A · legs heavy · 4"))),
        Scenario("strength_upper_lower", "Upper / lower, 4 days", "", options="strength=upper_lower",
                 checks=(all_weeks, says("plan", "Upper A", "Lower A", "Lower B", "Upper B"))),
        Scenario("strength_full_body_no_app", "A full-body plan, no gym app", "The plan shows without a log.", options="strength=full gym=off",
                 checks=(left_out("strength"), says("plan", "Full body A", "Full body B"))),
        Scenario("other_sports", "Climbs, plays padel, swam once", "A History tab per sport, the swim under Other.", (other_sports,),
                 (says("history", "All sports", "Climbing, padel and the other sports have a tab each", "Sports with fewer than"),
                  tabs("history", "volume", "shoes", "climbing", "padel", "other-sports"), says_not("strength", "Other sports"))),
        Scenario("plan_legs_no_rx", "Leg days without sets and reps", "", (plan(legs),), (all_weeks, says("plan", "A (PM): heavy"), says_not("plan", "RIR table →"))),
        Scenario("plan_renamed", "Own phase names", "", (plan(rename),), (all_weeks, says("load", ASSUMED)), warns="Race prep"),
        Scenario("plan_renamed_no_phases", "Own phase names, not described", "", (plan(rename), plan(drop_phases)), (all_weeks,), warns="Race prep"),
        Scenario("plan_like", "Own phase names based on ours", "They take our load targets.", (plan(rename), plan(like)), (all_weeks, says("load", "50–65%"), says_not("load", ASSUMED))),
        Scenario("plan_legs_light", "A light leg day in a longer workout", "Leg B + Shoulders with 6 leg sets ticks off the leg day.", (plan(legs), light_leg_day),
                 (all_weeks, light_legs_count)),
        Scenario("plan_legs_first_skipped", "The week's first leg day skipped", "Thursday's session is Thursday's; Tuesday's is the missed one.",
                 (first_leg_day_skipped,), (all_weeks, legs_on_their_day)),
        Scenario("plan_legs_renamed", "Own phase names and leg days", "", (plan(rename), plan(legs)), (all_weeks, says("plan", "A (PM): heavy")), warns="Race prep"),
        Scenario("no_hr_custom_plan", "Own phase names, no heart rate", "", (keep_hr(lambda i, n: False), no_history, plan(rename)), (no_load_verdict, no_hr_left_out, all_weeks, says("plan", "Race preparation"), says_not("plan", "– bpm")), warns="Race prep"),
        Scenario("plan_phase_comes_back", "The same phases twice", "", (plan(comes_back),), (all_weeks, says("plan", "Base (1 of 2)", "Base (2 of 2)", "10K block (2 of 2)"))),
        Scenario("plan_many_phases", "Eight phases", "", (plan(many),), (all_weeks, says("plan", "Phase number 7")), warns="p7"),
    ]),
]
SCENARIOS = [s for _, _, scenarios in GROUPS for s in scenarios]


def check(s: Scenario, root: Path):
    """Make scenario s in root and return what's wrong with it."""
    try:
        said = make(root, s.changes)
    except DemoError as e:
        return [str(e)]
    fails = [] if s.warns is None else need(("⚠" in said) == bool(s.warns) and s.warns in said, f"validate.py should warn about {s.warns!r}, said: {said.strip()}")
    built = Built(root)
    return fails + [f for c in (sane, links_ok, no_empty_tables, calendar_ok, v150_line_ends_now, run_pages, race_filters, race_pages, *s.checks) for f in c(built)]


def custom(words, start: str | None):
    """The athlete of --with, on top of the scenario `start` when there is one: no checks of its own, just the ones for every page."""
    options = picked(words)
    name = "_".join([*([start] if start else []), *(f"{k}-{v}" for k, v in options.items())]) or "demo"
    changes = next((s.changes for s in SCENARIOS if s.name == start), ())
    return Scenario(name, name, "", (*changes, *(c for k, v in options.items() for c in v_changes(k, v))), warns=None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="--with, the options:\n" + options_help())
    ap.add_argument("names", nargs="*", help="only the scenarios whose names start like these")
    ap.add_argument("--show", metavar="NAME", choices=[s.name for s in SCENARIOS], help="keep one scenario's pages and open them")
    ap.add_argument("--with", dest="options", metavar="OPTION=ANSWER", nargs="*", help="make an athlete from the options below (on top of --show's scenario, if given), keep its pages and open them")
    ap.add_argument("--options", dest="list_options", action="store_true", help="list the options of --with")
    ap.add_argument("--list", action="store_true", help="list the scenarios")
    args = ap.parse_args()
    if args.list:
        w = max(len(s.name) for s in SCENARIOS)
        for group, what, scenarios in GROUPS:
            print(f"\n{group}: {what}" + "".join(f"\n  {s.name:{w}}  {s.title}" + (f" ({s.about.rstrip('.')})" if s.about else "") for s in scenarios))
        return
    if args.list_options:
        print(options_help())
        return
    show = args.show or args.options is not None
    if args.options is not None:
        try:
            wanted = [custom(args.options, args.show)]
        except ValueError as e:
            sys.exit(str(e))
    else:
        wanted = [s for s in SCENARIOS if (s.name == args.show if args.show else not args.names or s.name.startswith(tuple(args.names)))]
    if not wanted:
        sys.exit("no scenario starts like that (--list shows them)")
    tmp = Path(tempfile.mkdtemp(prefix="pacecraft-pages-"))
    n_bad = 0
    try:
        for s in wanted:
            fails = check(s, (SHOWN if show else tmp) / s.name)
            n_bad += bool(fails)
            print(f"{'✗' if fails else '✓'} {s.name}" + "".join(f"\n    {f}" for f in fails), flush=True)
            if not show:
                shutil.rmtree(tmp / s.name, ignore_errors=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if show:
        root = SHOWN / wanted[0].name
        if page := first_page(root):
            print(f"pages in {root}")
            run(root, "build/open_page.py", page)
    else:
        print(f"pages: {len(wanted)} scenarios: {'ok' if not n_bad else f'{n_bad} failing'}")
    sys.exit(1 if n_bad else 0)


if __name__ == "__main__":
    main()
