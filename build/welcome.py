"""welcome.html: the setup page for a new athlete. Where setup stands, step by step, and what comes next.

    python3 welcome.py            # writes welcome.html in the project folder

Works before config.json exists, so it doesn't import config.py. The project folder is SPORTS_ROOT, else the
engine's own folder, or its parent when the engine sits inside a project (as in config.py; a project with no
config.json yet is recognised by its data/setup.json). Most of the state is checked on disk: the archive or
activity files, recent runs pulled from Strava, config.json, the athlete file, the pages, the plan. data/setup.json
(written by the sports-setup skill, schema in ../schemas/setup.json) adds what a script can't see: what the athlete
asked for, whether the archive was requested, which apps the agent checked, which interview topics are answered.
build.py rewrites the page at every build while setup isn't marked done.
"""

import html
import json
import os
from datetime import date
from pathlib import Path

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

# The interview (docs/setup.md): the essentials come first, the rest has a default the athlete can change any time.
ESSENTIALS = [("running", "Your running now"), ("goal", "Your goal"), ("races", "Races and dates"),
              ("days", "Days you can run, long-run day"), ("health", "Injuries and niggles"),
              ("sports", "Gym and other sports"), ("apps", "Watch and apps")]
LATER = [("units", "Units, timezone, season start", "metric, your timezone, September"),
         ("coaching", "How you like to be coached", "explain the why, flexible"),
         ("reviews", "Review day", "weekly, when you ask"),
         ("watch", "Workouts on the watch", "ask before each push"),
         ("scores", "Daily scores (pain, soreness)", "none until something recurs")]
APPS = {"strava": ("Strava", "new runs as they happen (needs a Strava subscription for its MCP)"),
        "coros": ("COROS", "recovery, FIT files, workouts on the watch"),
        "intervals": ("intervals.icu", "recovery for Garmin, Polar, Suunto, Apple Watch, Oura, WHOOP…"),
        "hevy": ("Hevy", "the gym: the Strength page")}


def jload(p: Path, default):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def history_state(st):
    """('done' | 'waiting' | 'todo', text)."""
    env = {} if jload(ROOT / "config.json", {}).get("isolated") else os.environ  # as config.py → ISOLATED
    export = Path(env.get("STRAVA_EXPORT_DIR") or ROOT / "strava-export")
    files = ROOT / "activity-files"
    n_files = sum(1 for p in files.rglob("*") if p.is_file() and p.name not in ("README.md", "activities.csv", "index.json")
                  and ".imported" not in p.parts) if files.is_dir() else 0
    recent = {r["id"] for s in sorted((DATA / "snapshots").glob("strava_runs_*.json")) for r in jload(s, {}).get("runs", [])}
    also = f" Meanwhile {len(recent)} recent runs came from Strava, so the pages already work." if recent else ""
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


def connections_state(st):
    con = st.get("connections") or {}
    if not con:
        return "todo", "<p>Which apps you use is part of the first questions. Strava is the one most people need.</p>"
    rows = []
    for key, c in con.items():
        name, what = APPS.get(key, (key, ""))
        mark = {"ok": ("done", "connected"), "todo": ("todo", "to connect"), "later": ("later", "later"),
                "no": ("later", "not used")}[c["status"]]
        rows.append(f'<li class="{mark[0]}"><b>{E(name)}</b> <span class="tag {mark[0]}">{mark[1]}</span>'
                    f'<br><span class="small">{E(c.get("note") or what)}</span></li>')
    pending = [c for c in con.values() if c["status"] == "todo"]
    return ("todo" if pending else "done"), f'<ul class="sub-steps">{"".join(rows)}</ul>'


def about_state(st):
    got = set(st.get("answered") or [])
    rows = "".join(f'<li class="{"done" if k in got else "todo"}">{E(t)}</li>' for k, t in ESSENTIALS)
    later = "".join(f'<li class="{"done" if k in got else "later"}">{E(t)}'
                    f'{"" if k in got else f" <span class=small>(for now: {E(d)})</span>"}</li>' for k, t, d in LATER)
    files = (ROOT / "config.json").exists() and (ROOT / "ATHLETE.md").exists()
    done = all(k in got for k, _ in ESSENTIALS) and files
    return ("done" if done else "todo"), (f'<p>The essentials, a few at a time:</p><ul class="sub-steps">{rows}</ul>'
                                          f'<details><summary>Later, with a default until then</summary><ul class="sub-steps">{later}</ul></details>')


def zones_state(st):
    cfg = jload(ROOT / "config.json", {})
    if not cfg.get("hr"):
        return "todo", "Estimated from your own runs (max HR, threshold, easy limit), shown to you with the evidence."
    hr, src = cfg["hr"], st.get("zones") or "data"
    nums = f"easy up to {hr['lt1']} bpm, threshold {hr['lthr']} bpm, max {hr['max']}."
    text = {"placeholder": "Rough defaults for now: " + nums + " They're replaced once your runs are in.",
            "provisional": "From your last weeks of runs: " + nums + " Checked again against your full history when it arrives.",
            "data": "From your running history: " + nums, "athlete": "Your own numbers: " + nums}[src]
    return ("done" if src in ("data", "athlete") else "partly"), text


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


STEPS = [("history", "Your running history", "you"), ("apps", "Connect your apps", "you + agent"),
         ("about", "About you", "agent asks"), ("zones", "Heart-rate zones", "agent"),
         ("pages", "Your pages", "agent"), ("plan", "Your plan", "together")]


def render(st) -> str:
    states = {"history": history_state(st), "apps": connections_state(st), "about": about_state(st),
              "zones": zones_state(st), "pages": pages_state(), "plan": plan_state(st)}
    n_done = sum(1 for s, _ in states.values() if s == "done")
    nxt = next((k for k, _, _ in STEPS if states[k][0] in ("todo", "partly")), None)
    lis = []
    for i, (key, title, who) in enumerate(STEPS, 1):
        s, body = states[key]
        body = body if body.lstrip().startswith("<") else f"<p>{body}</p>"
        lis.append(f'<li class="step {s}{" next" if key == nxt else ""}"><div class="num">{"✓" if s == "done" else i}</div>'
                   f'<div><h3>{title} <span class="who">{who}</span>'
                   f'{" <span class=tag>next</span>" if key == nxt else ""}{" <span class=\"tag waiting\">waiting</span>" if s == "waiting" else ""}</h3>'
                   f'{body}</div></li>')
    asked = st.get("asked")
    later = st.get("later") or []
    done = st.get("done") or n_done == len(STEPS)
    head = ("Setup is done. From now on:" if done else
            f"{n_done} of {len(STEPS)} steps done. Nothing here needs you to edit a file: tell the agent, and it writes and checks.")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Welcome · pacecraft</title><style>{CSS}</style></head>
<body><main>
<p class="brand">pacecraft</p>
<h1>Welcome</h1>
<p class="lede">pacecraft is a running coach that lives in this folder: an AI agent reads your runs, builds a plan with you and
reviews it every week, and these pages show the reasoning. Setup takes about 20 minutes of questions, plus a few hours'
wait for your Strava archive, and you don't have to wait for that to start.</p>
{f'<div class="goal"><span class="small">You came for</span><br><b>{E(asked)}</b><br><span class="small">Setup ends there.</span></div>' if asked else ""}
<p class="sub">{head}</p>
<ol class="steps">{"".join(lis)}</ol>
{f'<h2>Left for later</h2><ul class="plain">{"".join(f"<li>{E(x)}</li>" for x in later)}</ul>' if later else ""}
<h2>After setup: a normal week</h2>
<ul class="plain">
<li><b>You run</b> with your watch, as usual.</li>
<li><b>“Update my pages”</b>: the agent pulls your new runs and rebuilds the pages.</li>
<li><b>“How did the week go?”</b>: a short review against the plan; the next weeks are adjusted with you (and put on the watch, with COROS).</li>
<li><b>“My calf hurts”</b>, any day: pain is logged at once and followed up at every review until it's gone.</li>
</ul>
<p class="small">Updated {date.today():%-d %b %Y}. This page is rebuilt at every step of setup (build/welcome.py).</p>
</main></body></html>
"""


# A small subset of the pages' style (template.py), kept here because this page exists before config.json does.
CSS = """
:root{color-scheme:light;--bg:#fcfcfb;--card:#fff;--ink:#0b0b0b;--ink-2:#52514e;--ink-3:#7b7a75;--rule:#e6e5e0;--soft:#f3f2ee;
--s1:#2a78d6;--good:#0ca30c;--warn:#d97706}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#1a1a19;--card:#222220;--ink:#fff;--ink-2:#c3c2b7;--ink-3:#8e8d85;
--rule:#353532;--soft:#2a2a27;--s1:#3987e5;--good:#2fbf4a;--warn:#e39a2b}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--s1)}main{max-width:760px;margin:0 auto;padding:22px 16px 60px}
.brand{font-weight:650;margin:0;color:var(--ink-2)}h1{font-size:30px;margin:4px 0 6px;letter-spacing:-.02em}
h2{font-size:19px;margin:34px 0 6px;padding-top:8px;border-top:1px solid var(--rule)}
h3{font-size:16px;margin:0 0 2px}.lede{color:var(--ink-2);margin:0 0 16px}.sub{color:var(--ink-2)}.small{font-size:13px;color:var(--ink-3)}
code{font-size:13px;background:var(--soft);padding:1px 5px;border-radius:5px}
.goal{border:1px solid var(--rule);border-left:3px solid var(--s1);border-radius:10px;padding:10px 14px;margin:0 0 14px;background:var(--card)}
ol.steps{list-style:none;padding:0;margin:14px 0}
.step{display:grid;grid-template-columns:34px 1fr;gap:12px;background:var(--card);border:1px solid var(--rule);border-radius:12px;padding:12px 14px;margin:10px 0}
.step p{margin:4px 0;color:var(--ink-2)}.step.done{opacity:.78}.step.next{border-color:var(--s1);box-shadow:0 0 0 1px var(--s1)}
.num{width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-weight:650;font-size:14px;background:var(--soft);color:var(--ink-2)}
.step.done .num{background:var(--good);color:#fff}.step.waiting .num{background:var(--warn);color:#fff}.step.next .num{background:var(--s1);color:#fff}
.who{font-weight:400;font-size:12.5px;color:var(--ink-3);margin-left:4px}
.tag{display:inline-block;font-size:11.5px;font-weight:600;padding:0 7px;border-radius:999px;border:1px solid var(--s1);color:var(--s1);margin-left:4px;vertical-align:1px}
.tag.waiting,.tag.todo{border-color:var(--warn);color:var(--warn)}.tag.done{border-color:var(--good);color:var(--good)}.tag.later{border-color:var(--rule);color:var(--ink-3)}
ul.sub-steps{list-style:none;padding:0;margin:4px 0}ul.sub-steps li{padding:2px 0 2px 22px;position:relative;color:var(--ink-2)}
ul.sub-steps li:before{position:absolute;left:0;top:2px;width:16px;text-align:center}
ul.sub-steps li.done:before{content:"✓";color:var(--good);font-weight:700}ul.sub-steps li.todo:before{content:"○";color:var(--ink-3)}
ul.sub-steps li.later:before{content:"–";color:var(--ink-3)}
details summary{cursor:pointer;color:var(--ink-2);font-size:13.5px;margin-top:4px}
ul.plain{padding-left:18px;color:var(--ink-2)}ul.plain li{margin:4px 0}ul.plain b{color:var(--ink)}
"""


def main():
    st = jload(DATA / "setup.json", {})
    (ROOT / "welcome.html").write_text(render(st))
    print(f"wrote {ROOT / 'welcome.html'}")


if __name__ == "__main__":
    main()
