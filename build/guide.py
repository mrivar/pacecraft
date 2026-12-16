"""guide.html: the athlete's guide to pacecraft. While setting up, the setup checklist; after, how to use it.

    python3 guide.py            # writes guide.html in the project folder
    python3 guide.py --list     # what you can ask the agent, in the terminal (the same list as the page)

- **During setup** (data/setup.json exists and isn't done, or there's no config.json yet): "Welcome", the setup steps
  (run history, apps, the essential questions, zones, pages, plan) with who does each and where it stands, then what
  you can ask the agent.
- **After setup:** "Guide": what you can ask (in plain words, with the skill behind each), where things live, the docs;
  the setup steps fold into one line.

Works before config.json exists (a standalone page; it doesn't import config.py). Once config.json is there,
build.py writes it with the pages' header (render() → template.page), and every page's header links to it ("?",
or "Setup n/7" during setup: setup_progress()).

The project folder: SPORTS_ROOT, else the engine's folder, or its parent when the engine sits inside a project (as in
config.py; before config.json exists, the parent's data/setup.json says so). Most of the setup state is checked on
disk; data/setup.json (sports-setup, ../schemas/setup.json) adds what a script can't see: what the athlete asked
for, whether the archive was requested, which apps the agent checked, which interview topics are answered. A project
set up before the setup skill existed has no setup.json: its apps come from config.json → sources (or the older
`modules`) and its interview from the athlete file (config.json → athlete_file), so those steps don't stay open.
"""

import html
import json
import os
import re
import sys
import textwrap
from datetime import date
from pathlib import Path

import routes  # build/routes.py: how a watch's data reaches pacecraft (reads only its JSON: fine before config.json)

ENGINE = Path(__file__).resolve().parent.parent


def project_root() -> Path:
    if os.environ.get("SPORTS_ROOT"):
        return Path(os.environ["SPORTS_ROOT"]).resolve()
    if not (ENGINE / "config.json").exists() and any((ENGINE.parent / f).exists() for f in ("config.json", "data/setup.json")):
        return ENGINE.parent
    return ENGINE


ROOT = project_root()
DATA = ROOT / "data"
E = html.escape

# What the athlete can ask, in their words. Every skill in skills/ must appear here: check_skills() warns at build time.
ASK = [
    ("“Update my pages”", "Pulls your new runs and watch data, rebuilds the pages.", "sports-refresh"),
    ("“How did the week go?”", "The weekly review: planned against done, easy runs that weren't, load, how you feel. "
     "Adjusts the next weeks with you and puts them on the watch (COROS).", "sports-run-review"),
    ("“My calf hurts”, any day", "Logged at once, the plan adapts, and the coach asks about it at every review until "
     "it's gone. Small niggles too.", "sports-run-review"),
    ("“I want a plan for …”", "A plan from what your last weeks show, your goal and your days. You see the draft before "
     "anything is written.", "sports-plan"),
    ("“How's the gym going?”", "The strength review: what you did against the plan, balance, progression, how it fits "
     "with the running.", "sports-strength-review"),
    ("“I finished my race”", "Race debrief: result, pacing, what it says about the next targets.", "sports-run-review"),
    ("“Show X” / “track my knee”", "A change to the pages or a new thing to follow: settings, your data or a plugin, "
     "kept across upgrades.", ""),
    ("“I changed watch” / “my runs stopped coming in”", "Shows the ways in for your watch and phone, best first, step by "
     "step, and switches to the one you pick.", "sports-setup"),
    ("“Back up my data”", "Moves your plan and history into a git repo of their own, with pacecraft inside it, so "
     "they're versioned and updates still never clash.", ""),
    ("“Put my pages on a server”", "Your pages on a server or a computer that stays on, opened from your phone anywhere, "
     "with a Refresh button. Step by step, kept private to you.", "sports-server"),
    ("“Update pacecraft”", "Installs the new version without losing your settings, notes or changes.", "sports-upgrade"),
    ("“Set me up” / “the archive is here”", "Setup, or picking it up where it stopped.", "sports-setup"),
]
WHERE = [("config.json", "your settings: zones, units, where your data comes from, other sports (docs/config.md)"),
         ("ATHLETE.md", "your context: goals, constraints, injuries, decisions. Every review reads it first"),
         ("data/", "your plan, races, reviews and observations, and the raw pulls (docs/data.md)"),
         ("plugins/", "your own additions to the pages (docs/plugins.md)"),
         ("*.html", "the pages: rebuilt at every update, so change them by asking, never by editing them")]

# The interview (docs/setup.md): the essentials first; the rest has a default the athlete can change any time.
ESSENTIALS = [("running", "Your running now"), ("goal", "Your goal"), ("races", "Races and dates"),
              ("days", "Days you can run, long-run day"), ("health", "Injuries and niggles"),
              ("sports", "Gym and other sports"), ("apps", "Watch and apps")]
LATER = [("units", "Units, timezone, season start", "metric, your timezone, September"),
         ("coaching", "How you like to be coached", "explain the why, flexible"),
         ("reviews", "Review day", "weekly, when you ask"),
         ("watch", "Workouts on the watch", "ask before each push"),
         ("scores", "Daily scores (pain, soreness)", "none until something recurs")]
# The apps besides the route, from routes.json → apps (routes.py --check keeps them in step with the connectors): {key:
# (label, what it brings, level)}. Gym apps are one row: the one in use, else a single "Gym app" row listing them.
APPS = {k: (a["label"], a["what"], a["level"]) for k, a in routes.APPS.items() if a.get("in_guide", True)}
GYM_APPS = [k for k in routes.GYM]
# How much each piece matters: shown as a label on every step, app and question.
LEVELS = {"required": "pacecraft can't work without it", "recommended": "it works without, much better with",
          "optional": "only if you use it"}


def lvl(level: str) -> str:
    return f'<span class="lvl {level}" title="{LEVELS[level]}">{level}</span>' if level else ""


def jload(p: Path, default):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def check_skills():
    """Skills in skills/ that the 'What you can ask' table doesn't mention, names in it that aren't skills, and
    skills that AGENTS.md → Skills doesn't point to (agents other than Claude Code find them only there)."""
    have = {p.parent.name for p in (ENGINE / "skills").glob("*/SKILL.md")}
    named = {s for _, _, s in ASK if s}
    agents = (ENGINE / "AGENTS.md").read_text()
    return sorted(have - named), sorted(named - have), sorted(s for s in have if f"skills/{s}/SKILL.md" not in agents)


# ── setup state ──────────────────────────────────────────────────────────────

def athlete_path() -> Path:
    """The athlete file: config.json → athlete_file, as config.py reads it."""
    return ROOT / (jload(ROOT / "config.json", {}).get("athlete_file") or "ATHLETE.md")


def configured_sources() -> dict:
    """{capability: [connector, …]} as config.py reads it (the older `modules` included); {} before config.json."""
    if not (ROOT / "config.json").exists():
        return {}
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import config
        return config.SOURCES
    except (Exception, SystemExit):  # noqa: BLE001: config.py can't load here: the sources as written
        return {k: v if isinstance(v, list) else [v] for k, v in (jload(ROOT / "config.json", {}).get("sources") or {}).items()}




def configured_apps() -> dict:
    """The apps config.json already uses, as setup.json → connections would record them (for a project with no setup.json)."""
    return {a: {"status": "ok"} for v in configured_sources().values() for c in v if (a := routes.app_of(c))}


def snapshot_runs() -> set:
    """Ids of the runs in the snapshots (runs_*, or the older strava_runs_*: build/snapshots.py; not imported here, guide.py
    runs before config.json exists)."""
    return {r["id"] for pat in ("runs_*.json", "strava_runs_*.json") for s in (DATA / "snapshots").glob(pat)
            for r in jload(s, {}).get("runs", [])}


def history_state(st):
    """('done' | 'waiting' | 'todo', html)."""
    env = {} if jload(ROOT / "config.json", {}).get("isolated") else os.environ  # as config.py → ISOLATED
    export = Path(env.get("STRAVA_EXPORT_DIR") or ROOT / "strava-export")
    files = Path(env.get("ACTIVITY_FILES_DIR") or ROOT / "activity-files")
    n_files = sum(1 for p in files.rglob("*") if p.is_file() and p.name not in ("README.md", "activities.csv", "index.json")
                  and ".imported" not in p.parts) if files.is_dir() else 0
    recent = snapshot_runs()
    also = f" Meanwhile {len(recent)} recent runs came in, so the pages already work." if recent else ""
    if (export / "activities.csv").exists():
        return "done", "Your Strava archive is in place: your whole running history."
    if n_files:
        return "done", f"{n_files} activity files from your watch are in <code>activity-files/</code>."
    asked = (st.get("history") or {}).get("requested")
    if asked:
        days = (date.today() - date.fromisoformat(asked)).days
        return "waiting", (f"Strava archive requested {'today' if days == 0 else f'{days} days ago'}: Strava emails a link, "
                           "usually within a few hours. Unzip it into <code>strava-export/</code> and tell the agent." + also)
    return "todo", ("Request your Strava archive now, it takes a few hours: Strava → Settings → My Account → "
                    "<i>Download or Delete Your Account</i> → <i>Request your archive</i>. No Strava? Your watch's own export "
                    "(Garmin, COROS, Suunto…) or any FIT / GPX / TCX files go in <code>activity-files/</code>." + also)


def route_html(dev: dict) -> str:
    """The chosen route as a checklist (who does each step), its notes and check, and the other options folded."""
    rid, watch = dev.get("route"), dev.get("watch")
    r = routes.ROUTES.get(rid)
    if not r:
        return ""
    checked = dev.get("checked")
    code = lambda t: re.sub(r"((?:python3|pip|claude) .+?)(?=[.,;:](?:\s|$)|\s\(|$)", r"<code>\1</code>", E(t))  # commands as code
    lis = "".join(f'<li class="g-{"done" if checked else "todo"}"><span class="who">{"you" if x["who"] == "you" else "agent"}</span> '
                  f'{code(x["text"])}{" <span class=small>(check in the app: from forums or its listing)</span>" if x["level"] == "check" else ""}</li>'
                  for x in routes.steps(rid, watch))
    notes = "".join(f'<p class="small">{E(n)}</p>' for n in routes.notes(rid))
    after = (f'<p class="small">{"✓ Checked" if checked else "Then"}: {E(r["check"])}.</p>' if r.get("check") else "")
    others = [o for o in routes.recommend(watch, dev.get("phone") or "any", bool(dev.get("strava_subscription"))) if o != rid] if watch in routes.WATCHES else []
    alt = ("<details><summary>Other ways in for your watch</summary><ul class=\"plain\">"
           + "".join(f"<li><b>{E(routes.ROUTES[o]['title'])}</b>: {E(routes.ROUTES[o]['summary'])}</li>" for o in others)
           + "</ul></details>") if others else ""
    label = routes.WATCHES.get(watch, {}).get("label", watch or "")
    return (f'<div class="g-route"><p><b>Your route: {E(r["title"])}</b> <span class="small">({E(label)}'
            f'{", " + {"ios": "iPhone", "android": "Android"}.get(dev.get("phone"), "") if dev.get("phone") in ("ios", "android") else ""})</span><br>'
            f'<span class="small">{E(r["summary"])}</span></p><ul class="g-checks g-steps">{lis}</ul>{notes}{after}{alt}</div>')


def connections_state(st):
    dev = st.get("devices") or {}
    lead = route_html(dev) or ('<p>Which watch and phone you use, and whether you pay for Strava, decide how new runs reach '
                               'pacecraft: tell the agent, and it shows you the way in for yours, step by step.</p>')
    con = st.get("connections") or {}
    inferred = not con and not dev.get("route") and configured_apps()  # set up before setup.json: what config.json uses
    if inferred:
        con = inferred
    rows = []
    # with a route chosen, only the apps that matter to it: Strava, what the athlete connected, what the route uses;
    # gym apps: the one in use or chosen (devices.gym), else one row listing them (none when devices.gym is "none")
    used = {routes.app_of(c) for c in (routes.ROUTES.get(dev.get("route"), {}).get("sources") or {}).values()}
    gym = dev.get("gym") or next((k for k in con if k in GYM_APPS), None)
    keep = lambda k: (k in con or k == gym) if k in GYM_APPS else (
        not dev.get("route") or k in con or k == "strava" or k in used or (k == "coros" and dev.get("watch") == "coros"))
    shown = [k for k in APPS if k in con] if inferred else [k for k in APPS if keep(k)]
    if not inferred and not gym:
        shown.append("gym")
    others = {"gym": ("Gym app", "only if you log the gym: " + ", ".join(re.sub(r"^The ", "the ", routes.GYM[k]["label"]) for k in GYM_APPS)
                      + ". Tell the agent which, or none", "optional")}
    for key in shown + [k for k in con if k not in APPS]:
        name, what, level = APPS.get(key) or others.get(key) or (key, "", "optional")
        c = con.get(key)
        mark = {"ok": ("done", "connected"), "todo": ("todo", "to connect"), "later": ("later", "later"),
                "no": ("later", "not used")}[c["status"]] if c else ("todo", "")
        status = f' <span class="gtag g-{mark[0]}">{mark[1]}</span>' if mark[1] else ""
        rows.append(f'<li class="g-{mark[0]}"><b>{E(name)}</b> {lvl(level)}{status}'
                    f'<br><span class="small">{E((c or {}).get("note") or what)}</span></li>')
    pending = not con or any(c["status"] == "todo" for c in con.values()) or not (dev.get("route") or inferred)
    unchecked = bool(dev.get("route")) and not dev.get("checked") and routes.ROUTES.get(dev["route"], {}).get("check")
    state = "todo" if pending else "partly" if unchecked else "done"
    return state, lead + f'<ul class="g-checks">{"".join(rows)}</ul>'


def about_state(st):
    files = (ROOT / "config.json").exists() and athlete_path().exists()
    # no setup.json: set up by hand, and the answers live in the athlete file
    got = set(st.get("answered") or ([k for k, _ in ESSENTIALS] if not st and files else []))
    rows = "".join(f'<li class="g-{"done" if k in got else "todo"}">{E(t)}</li>' for k, t in ESSENTIALS)
    later = "".join(f'<li class="g-{"done" if k in got else "later"}">{E(t)}'
                    f'{"" if k in got else f" <span class=small>(for now: {E(d)})</span>"}</li>' for k, t, d in LATER)
    done = all(k in got for k, _ in ESSENTIALS) and files
    return ("done" if done else "todo"), (f'<p>The essentials {lvl("required")}, a few at a time:</p><ul class="g-checks">{rows}</ul>'
                                          f'<details><summary>Later {lvl("optional")}: a default until you change it</summary><ul class="g-checks">{later}</ul></details>')


def zones_state(st):
    cfg = jload(ROOT / "config.json", {})
    if not cfg.get("hr"):
        return "todo", ("Estimated from your own runs (max HR, threshold, easy limit), shown to you with the evidence. "
                        "Not enough heart-rate data? Your watch's zones, a lab test, a 30-minute test run or, "
                        "as a last resort, your age.")
    hr, src = cfg["hr"], st.get("zones") or "data"
    nums = f"easy up to {hr['lt1']} bpm, threshold {hr['lthr']} bpm, max {hr['max']}."
    text = {"placeholder": "Rough defaults for now: " + nums + " They're replaced once your runs are in.",
            "estimate": "From a formula (your age or max HR): " + nums + " Rough: a 30-minute test or your runs' "
                        "heart rate will replace it.",
            "provisional": "From your last weeks of runs: " + nums + " Checked again against your full history when it arrives.",
            "data": "From your running history: " + nums, "athlete": "Your own numbers or test: " + nums}[src]
    return ("done" if src in ("data", "athlete") else "partly"), text


def backup_state(st):
    """Is the athlete's data in a git repo of its own (the engine a submodule, or any repo that isn't the engine's)?"""
    import subprocess
    top = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
    own_repo = bool(top) and Path(top).resolve() != ENGINE  # the project is versioned somewhere, and not as the engine's clone
    if own_repo:
        return "done", ("Your settings, plan and history are in a git repo of their own, with pacecraft in "
                        "<code>engine/</code>: back it up by pushing it to a private remote.")
    if st.get("backup") == "no":
        return "skipped", ("Not backed up: your plan and history live only on this computer. Say "
                           "“back up my data” any time to move them into a git repo of their own.")
    return "todo", ("Your plan, reviews and history aren't backed up in this copy of pacecraft (git ignores them on "
                    "purpose, so updates never clash). The agent can move them into a folder of their own with "
                    "git, keeping pacecraft inside it, so they're versioned and updates still never clash.")


def pages_state():
    if (ROOT / "index.html").exists():
        return "done", 'Built. Start with the <a href="index.html">overview</a>; every page says what it shows.'
    return "todo", "Your week, plan, load, fitness, races and history, built from your runs."


def plan_state(st):
    weeks = jload(DATA / "plan.json", {}).get("weeks") or []
    goals = jload(DATA / "races.json", {}).get("goals") or []
    if weeks:
        end = max(w["start"] for w in weeks)
        return "done", f'{len(weeks)} weeks, to {date.fromisoformat(end):%-d %b %Y}: <a href="plan.html">the plan</a>.'
    g = f" towards {E(goals[0].get('race') or 'your goal')}" if goals else ""
    return "todo", (f"Built with you{g}: from what your last 12 weeks show, the days you can run and your other sports. "
                    "You see the draft before anything is written.")


STEPS = [("history", "Your running history", "you", "required"), ("backup", "Back up your data", "agent", "recommended"),
         ("apps", "Connect your apps", "you + agent", ""),
         ("about", "About you", "agent asks", ""), ("zones", "Heart-rate zones", "agent", "required"),
         ("pages", "Your pages", "agent", ""), ("plan", "Your plan", "together", "recommended")]


def in_setup(st) -> bool:
    return not (ROOT / "config.json").exists() or (bool(st) and not st.get("done"))


def setup_state():
    """(setup.json, {step: (status, html)}, in_setup)."""
    st = jload(DATA / "setup.json", {})
    states = {"history": history_state(st), "apps": connections_state(st), "about": about_state(st),
              "zones": zones_state(st), "pages": pages_state(), "plan": plan_state(st), "backup": backup_state(st)}
    if gym_only() and states["history"][0] == "todo":
        states["history"] = ("skipped", "Not needed while you only train in the gym. Start running and this is where your history comes in: " + states["history"][1])
    return st, states, in_setup(st)


def setup_summary():
    """What the pages need to know of setup: {"in_setup": bool, "history": "done" | "waiting" | "todo"}."""
    st = jload(DATA / "setup.json", {})
    return {"in_setup": in_setup(st), "history": history_state(st)[0]}


def gym_only() -> bool:
    """Trains in the gym and doesn't run: gym sessions, but no runs, none planned, no goal race, and no running history on its
    way. Worked out from the data at every build, so a first run, a running plan or a goal race ends it by itself."""
    if not jload(DATA / "strength.json", {}).get("sessions"):
        return False
    if jload(DATA / "runs.json", {}).get("runs") or snapshot_runs():
        return False
    planned = any(x and x.get("t") in ("easy", "long", "quality", "race") for w in jload(DATA / "plan.json", {}).get("weeks") or []
                  for day in w["days"].values() for x in day)
    return not planned and not jload(DATA / "races.json", {}).get("goals") and history_state(jload(DATA / "setup.json", {}))[0] != "waiting"


def setup_progress():
    """'n/7' while setting up (for the header link), else None."""
    st, states, in_setup = setup_state()
    return f"{sum(1 for s, _ in states.values() if s in ('done', 'skipped'))}/{len(STEPS)}" if in_setup else None


# ── the page ─────────────────────────────────────────────────────────────────

def steps_html(states):
    nxt = next((k for k, _, _, _ in STEPS if states[k][0] in ("todo", "partly")), None)
    lis = []
    for i, (key, title, who, level) in enumerate(STEPS, 1):
        s, body = states[key]
        if key == "history" and s == "skipped":  # gym only
            level = "optional"
        body = body if body.lstrip().startswith("<") else f"<p>{body}</p>"
        tags = (" <span class=gtag>next</span>" if key == nxt else "") + (' <span class="gtag g-waiting">waiting</span>' if s == "waiting" else "")
        lis.append(f'<li class="step g-{s}{" g-next" if key == nxt else ""}"><div class="num">{"✓" if s == "done" else i}</div>'
                   f'<div><h3>{title} <span class="who">{who}</span> {lvl(level)}{tags}</h3>{body}</div></li>')
    return f'<ol class="steps">{"".join(lis)}</ol>'


def ask_html():
    rows = "".join(f'<tr><td><b>{say}</b></td><td>{E(what)}</td><td>{f"<code>/{s}</code>" if s else ""}</td></tr>' for say, what, s in ASK)
    return (f'<div class="tw"><table class="ask"><thead><tr><th>Say</th><th>What happens</th><th>Claude Code</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>'
            '<p class="small">Plain words work with any agent; the last column is the same thing as a Claude Code command. '
            'Each runs a skill (<code>skills/</code>): the written procedure the agent follows.</p>')


def where_html():
    docs = os.path.relpath(ENGINE / "docs", ROOT)
    rows = "".join(f"<li><code>{E(f)}</code>: {E(w)}</li>" for f, w in [(athlete_path().name if f == "ATHLETE.md" else f, w) for f, w in WHERE])
    links = " · ".join(f'<a href="{docs}/{f}.md">{n}</a>' for f, n in (("pages", "the pages"), ("coaching", "how the coaching works"),
                                                                        ("metrics", "every number"), ("customising", "making it yours")))
    return f'<ul class="plain">{rows}</ul><p class="small">More: {links}.</p>'


def data_html(st) -> str:
    """After setup: the route the data comes by, and the connectors config.json → sources names."""
    dev = st.get("devices") or {}
    r = routes.ROUTES.get(dev.get("route"))
    src = configured_sources()
    if not r and not src:
        return ""
    try:  # the connectors' own labels (config.json exists here, so the registry can load)
        from sources import load_all
        label = {n: c.label for n, c in load_all()[0].items()}
    except (Exception, SystemExit):  # noqa: BLE001: fall back to the names
        label = {}
    caps = {"history": "Run history", "activities": "New runs", "gear": "Shoes", "fit_files": "Run files", "training_effect": "Training effect",
            "other_sports": "Other sports", "wellness": "Recovery (HRV, sleep)", "strength": "Gym", "workouts_out": "Workouts to the watch"}
    rows = "".join(f"<li><b>{E(caps.get(cap, cap))}</b>: {E(', '.join(label.get(x, x) for x in (v if isinstance(v, list) else [v])))}</li>"
                   for cap, v in src.items())
    head = f'<p><b>{E(r["title"])}</b>: {E(r["summary"])}</p>' if r else ""
    return (f'<h2>Where your data comes from</h2>{head}<ul class="plain">{rows}</ul>'
            '<p class="small">Changed watch or phone, or a route stopped working? Tell the agent: it shows the other ways in '
            '(<code>python3 build/routes.py</code>) and switches.</p>')


def body(st, states, in_setup):
    n_done = sum(1 for s, _ in states.values() if s in ("done", "skipped"))
    asked = st.get("asked")
    later = st.get("later") or []
    later_html = f'<h2>Left for later</h2><ul class="plain">{"".join(f"<li>{E(x)}</li>" for x in later)}</ul>' if later else ""
    if in_setup:
        return f"""<h1>Welcome</h1>
<p class="lede">pacecraft is a running coach that lives in this folder: an AI agent reads your runs, builds a plan with you and
reviews it every week, and these pages show the reasoning. Setup takes about 20 minutes of questions, plus a few hours'
wait for your Strava archive, and you don't have to wait for that to start.</p>
{f'<div class="g-goal"><span class="small">You came for</span><br><b>{E(asked)}</b><br><span class="small">Setup ends there.</span></div>' if asked else ""}
<p class="sub">{n_done} of {len(STEPS)} steps done. Nothing here needs you to edit a file: tell the agent, and it writes and checks.</p>
<p class="small lvl-key">{" · ".join(f"{lvl(k)} {v}" for k, v in LEVELS.items())}</p>
{steps_html(states)}
{later_html}
<h2>Once you're set up: what you can ask</h2>
<p class="sub">A normal week: you run as usual, say “update my pages” when you want to look, and “how did the week go?” once a week.</p>
{ask_html()}
<p class="small">This page is rebuilt at every step of setup; afterwards it stays as your guide (the “?” at the top of every page).</p>"""
    return f"""<h1>Guide</h1>
<p class="lede">pacecraft coaches through an AI agent: you talk to it in plain words, it pulls your data, decides with you and
rebuilds these pages. A normal week: you run as usual, say “update my pages” when you want to look, and “how did the
week go?” once a week. Pain, any day.</p>
<h2>What you can ask</h2>
{ask_html()}
{data_html(st)}
<h2>Where things live</h2>
{where_html()}
{later_html}
<details class="setup"><summary>{f"Setup ✓ (all {len(STEPS)} steps)" if n_done == len(STEPS) else f"Setup: {n_done} of {len(STEPS)} steps done"}</summary>{steps_html(states)}</details>"""


# The guide's own styles; on the pages they sit on top of template.CSS. STANDALONE_CSS is the small subset of the
# pages' style used before config.json exists (template.py can't be imported then).
GUIDE_CSS = """
.g-goal{border:1px solid var(--rule);border-left:3px solid var(--s1);border-radius:10px;padding:10px 14px;margin:0 0 14px;background:var(--card)}
ol.steps{list-style:none;padding:0;margin:14px 0;max-width:760px}
.step{display:grid;grid-template-columns:34px 1fr;gap:12px;background:var(--card);border:1px solid var(--rule);border-radius:12px;padding:12px 14px;margin:10px 0}
.step h3{margin:0 0 2px;font-size:16px}.step p{margin:4px 0;color:var(--ink-2)}.step.g-done{opacity:.8}.step.g-next{border-color:var(--s1);box-shadow:0 0 0 1px var(--s1)}
.step .num{width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-weight:650;font-size:14px;background:var(--soft);color:var(--ink-2)}
.step.g-skipped .num{background:var(--soft);color:var(--ink-3)}.step.g-skipped{opacity:.8}
.step.g-done .num{background:var(--good);color:#fff}.step.g-waiting .num{background:var(--caution);color:#fff}.step.g-next .num{background:var(--s1);color:#fff}
.step .who{font-weight:400;font-size:12.5px;color:var(--ink-3);margin-left:4px}
.gtag{display:inline-block;font-size:11.5px;font-weight:600;padding:0 7px;border-radius:999px;border:1px solid var(--s1);color:var(--s1);margin-left:4px;vertical-align:1px}
.lvl{display:inline-block;font-size:11px;font-weight:600;letter-spacing:.02em;padding:0 6px;border-radius:5px;margin-left:2px;vertical-align:1px;
  background:var(--soft);color:var(--ink-3)}
.lvl.required{background:color-mix(in srgb,var(--ink) 10%,transparent);color:var(--ink)}
.lvl.recommended{background:color-mix(in srgb,var(--s1) 14%,transparent);color:var(--s1)}
.lvl-key .lvl{margin:0 2px 0 0}
.gtag.g-waiting,.gtag.g-todo{border-color:var(--caution);color:var(--caution)}.gtag.g-done{border-color:var(--good);color:var(--good)}.gtag.g-later{border-color:var(--rule);color:var(--ink-3)}
ul.g-checks{list-style:none;padding:0;margin:4px 0}ul.g-checks li{padding:2px 0 2px 22px;position:relative;color:var(--ink-2)}
ul.g-checks li:before{position:absolute;left:0;top:2px;width:16px;text-align:center}
ul.g-checks li.g-done:before{content:"✓";color:var(--good);font-weight:700}ul.g-checks li.g-todo:before{content:"○";color:var(--ink-3)}
ul.g-checks li.g-later:before{content:"–";color:var(--ink-3)}
.g-route{border:1px solid var(--rule);border-radius:10px;padding:8px 12px;margin:6px 0 10px;background:var(--soft)}.g-route p{margin:2px 0}
ul.g-steps .who{display:inline-block;min-width:44px;font-size:11.5px;font-weight:600;color:var(--ink-3)}
details summary{cursor:pointer;color:var(--ink-2);font-size:13.5px;margin-top:4px}details.setup{margin-top:34px}
ul.plain{padding-left:18px;color:var(--ink-2);max-width:760px}ul.plain li{margin:4px 0}ul.plain b{color:var(--ink)}
.tw{overflow-x:auto}table.ask{border-collapse:collapse;width:100%;max-width:900px;font-size:14px}
table.ask th{text-align:left;font-size:12.5px;color:var(--ink-3);font-weight:600;padding:6px 10px 6px 0;border-bottom:1px solid var(--rule)}
table.ask td{padding:8px 10px 8px 0;border-bottom:1px solid var(--rule);vertical-align:top;color:var(--ink-2)}
table.ask td:first-child{color:var(--ink);min-width:150px}table.ask td:last-child{white-space:nowrap}
@media (max-width:560px){table.ask thead{display:none}table.ask tr{display:block;padding:8px 0;border-bottom:1px solid var(--rule)}table.ask td{display:block;border:0;padding:1px 0}table.ask td:first-child{min-width:0}table.ask td:last-child{font-size:12.5px}}
"""
STANDALONE_CSS = """
:root{color-scheme:light;--bg:#fcfcfb;--card:#fff;--ink:#0b0b0b;--ink-2:#52514e;--ink-3:#7b7a75;--rule:#e6e5e0;--soft:#f3f2ee;
--s1:#2a78d6;--good:#0ca30c;--caution:#d97706}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#1a1a19;--card:#222220;--ink:#fff;--ink-2:#c3c2b7;--ink-3:#8e8d85;
--rule:#353532;--soft:#2a2a27;--s1:#3987e5;--good:#2fbf4a;--caution:#e39a2b}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--s1)}main{max-width:900px;margin:0 auto;padding:22px 16px 60px}
.brand{font-weight:650;margin:0;color:var(--ink-2)}h1{font-size:30px;margin:4px 0 6px;letter-spacing:-.02em}
h2{font-size:19px;margin:34px 0 6px;padding-top:8px;border-top:1px solid var(--rule)}
.lede{color:var(--ink-2);margin:0 0 16px;max-width:760px}.sub{color:var(--ink-2)}.small{font-size:13px;color:var(--ink-3)}
code{font-size:13px;background:var(--soft);padding:1px 5px;border-radius:5px}
"""


def render():
    """(filename, html) with the pages' header when config.json exists, standalone before."""
    st, states, in_setup = setup_state()
    inner = f"<style>{GUIDE_CSS}</style>\n" + body(st, states, in_setup)
    title = "Welcome · pacecraft" if in_setup else "Guide · pacecraft"
    if (ROOT / "config.json").exists():
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import template
        return template.page("guide.html", title.split(" · ")[0], "What you can ask the agent, and where setup stands.", inner, {}, "",
                             date.today().isoformat(), toc=False)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{STANDALONE_CSS}</style></head>
<body><main><p class="brand">pacecraft</p>
{inner}
</main></body></html>
"""


def list_text() -> str:
    """The 'What you can ask' list as plain text: guide.py --list, and what the agent answers to "help"."""
    plain = lambda t: re.sub(r"<[^>]+>", "", t).replace("&amp;", "&")
    w = max(len(plain(say)) for say, _, _ in ASK)
    lines = ["What you can ask the agent (plain words work with any agent; the Claude Code command in brackets):", ""]
    for say, what, skill in ASK:
        text = textwrap.wrap(what + (f" [/{skill}]" if skill else ""), max(40, 110 - w - 4), break_on_hyphens=False)
        lines.append(f"  {plain(say):<{w}}  {text[0]}")
        lines += [f"  {'':<{w}}  {t}" for t in text[1:]]
    lines += ["", f"More: {ROOT / 'guide.html'} (the ? at the top of every page)."]
    return "\n".join(lines)


def main():
    if "--list" in sys.argv:
        print(list_text())
        return
    (ROOT / "guide.html").write_text(render())
    missing, unknown, unlisted = check_skills()
    for s in missing:
        print(f"warning: skill {s} isn't in guide.py → ASK: add what to say for it")
    for s in unknown:
        print(f"warning: guide.py → ASK names {s}, which isn't in skills/")
    for s in unlisted:
        print(f"warning: skill {s} isn't in AGENTS.md → Skills: add a row for it")
    print("wrote guide.html")


if __name__ == "__main__":
    main()
