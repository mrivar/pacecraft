<h1><img src="docs/img/icon.svg" width="64" height="64" alt="" align="absmiddle"> pacecraft</h1>

**Your own running coach: analysis pages and AI-agent skills built from your Strava, watch and gym data.**

![The overview page in dark mode: this week against the plan, status tiles, and a month calendar of done and planned sessions](docs/img/overview-dark.png)

Tell it your goal races and what you want from your running, and an AI agent builds a training plan with you: phases,
weekly volume, long runs and quality sessions, fitted around the days you can train and your other sports. Then every
week it looks at what you actually ran, talks it through with you, adjusts your plan and puts the next workouts on
your watch (COROS today). A set of pages shows the reasoning: load, fitness, recovery, races. Most apps show your
data; pacecraft also coaches with it, and every rule it follows is written down for you to read and change.

It runs with any agent that can run Python and call MCP servers (Claude Code, Codex…), and your data stays on your
machine.

![A tour of the pages in the header's order: overview, plan, strength, reviews, load, recovery, fitness, races, history, then the guide](docs/img/tour.gif)

## How a week works

- **You run**, as usual, with whatever watch you have.
- **"Update my running pages"**: the agent pulls your new runs and watch data and rebuilds the pages.
- **"How did the week go?"**: a short review. The agent compares the week with the plan, flags easy runs that weren't
  easy or a load that's creeping up, asks how you feel, and agrees the next weeks with you. On a COROS watch, the
  workouts land on the watch.
- **Any day: "my calf hurts"**: tell it about pain as soon as it appears, even a small one. It's logged, the plan
  adapts, and the coach asks about it at every review until it's gone.

No plan yet? Ask for one ("I want a plan for my half in March"): the agent drafts it with you, around your goal race and
the days you can train, from what your last weeks of running show.

## What you see

**Overview** of the week and the month · the **Plan** week by week · every **Review** and observation · **Load**
(how hard you train, against the phase's target) · **Fitness** (pace at a fixed easy heart rate, drift) · **Races**
(race-day plans, PRs, build-ups) · **History** · and, optionally, **Recovery** (HRV, resting HR, sleep) and
**Strength** (gym logs). Light and dark, phone-friendly, metric or imperial; they open in any browser, or inside Obsidian if your project lives in
a vault. What each page shows: [docs/pages.md](docs/pages.md).

## Try it

The demo athlete is invented: a year of synthetic runs, a plan, a review and a goal race. No accounts needed.

```bash
git clone https://github.com/mrivar/pacecraft.git && cd pacecraft
python3 demo/make_demo.py
SPORTS_ROOT=demo python3 build/refresh.py
# then open demo/index.html in a browser
```

For yourself: clone it, open your agent in the folder and tell it what you want ("set me up", or straight away
"I want a plan for my half marathon in March"). The agent guides you from there:

1. **Your run history.** It asks you to request your Strava archive first (free), since Strava takes a few hours to
   send it, or to use your watch's own export (Garmin, COROS, Suunto…).
2. **Your watch and apps.** It asks which watch and phone you use, and shows the ways your new runs can come in, best
   first, step by step: your watch maker's own connection, intervals.icu, a phone app's export, or Strava's MCP if you
   pay for Strava. Hevy for the gym.
3. **A few questions,** three at a time with sensible defaults: your running now, goal, races, days you can run,
   injuries, other sports. Everything else can wait.
4. **Pages the same day.** Your recent runs come straight from your connections, so you don't wait for the archive; your
   heart-rate zones are estimated from your runs and shown to you with the evidence.
5. **What you came for,** usually a first plan: you see a draft of it before anything is written.

The agent opens a setup page in your browser that shows where you are, and setup picks up where it stopped if you
come back later. Afterwards that page is your guide to what you can ask: the "?" at the top of every page. Doing it by hand: [SETUP.md](SETUP.md).

## Works with

- **Runs, no Strava subscription needed:** COROS and Garmin and Polar directly, Suunto, Wahoo, Huawei and others
  through intervals.icu, Apple Watch and bands (Xiaomi, Samsung…) through the phone's health app; or Strava's MCP with
  a subscription. History: the Strava archive (free) or the watch's own export.
- **Recovery:** COROS, Garmin and Polar directly, or Suunto, Apple Watch, Oura, WHOOP and others through intervals.icu.
- **Workouts on the watch:** COROS.
- **Gym:** Hevy.
- **Agents:** Claude Code, Codex, or any agent that runs Python and calls MCP servers.

Each connection, per brand: [docs/integrations.md](docs/integrations.md); why Strava's API isn't one of them:
[Why not Strava's API](docs/integrations.md#why-not-stravas-api).

## Principles

- **Your data stays yours:** everything lives in your folder; the only connections are the ones you set up.
- **Nothing to install** beyond Python 3.12: no packages (the one exception is an opt-in, unofficial Garmin
  connector), and pages that open straight from disk.
- **The coaching is written down:** mostly easy running by heart rate, one quality session a week, gradual
  increases, recovery judged against your own baseline ([docs/coaching.md](docs/coaching.md)). Every number on the
  pages is defined ([docs/metrics.md](docs/metrics.md)).
- **Make it yours without forking:** settings, your own notes and plugins survive every upgrade
  ([docs/customising.md](docs/customising.md)); start a plugin from the examples (a daily pain score, a skill
  progression read from Hevy).

## For developers

```
 MCP connectors (Strava, COROS) ──(agent)──► data/snapshots/ ──┐
 API connectors (intervals.icu, Garmin, Polar, Hevy) ──────────┤
 Strava archive, activity files, folders that fill themselves ─┼──► build/refresh.py ──► the pages (*.html)
 config.json, plan.json, races.json, reviews ──────────────────┘
                                                                    validate → pull → extract → metrics → build
```

Every source is a connector (`build/sources/`, [docs/connectors.md](docs/connectors.md)): adding one never touches the
metrics or the pages. The agent only does what needs an agent: it calls the MCP servers, writes their results as JSON snapshots (each kind
has a schema in `schemas/`, checked before every build) and makes the coaching decisions with you. Scripts do the
rest, the same way every time. Agents start at [AGENTS.md](AGENTS.md); the skills are in `skills/` (Claude Code
finds them through `.claude/skills`).

Docs: [pages](docs/pages.md) · [metrics](docs/metrics.md) · [coaching](docs/coaching.md) ·
[config](docs/config.md) · [data](docs/data.md) · [connectors](docs/connectors.md) · [integrations](docs/integrations.md) ·
[sources](docs/sources.md) · [customising](docs/customising.md) · [plugins](docs/plugins.md) ·
[setup interview](docs/setup.md).

On Linux and macOS, `make` lists shortcuts for the commands run by hand (`make rebuild`, `make serve`, `make open
PAGE=load`, `make check-save` / `make check` around an engine change…); each shows the plain `python3 build/…` command it
runs, for Windows. With pacecraft as a submodule: `make -C engine <target>` from the project.

Pull requests are welcome. Run `python3 build/scan_personal.py . --deny <your private list>` before pushing
anything, so none of your own data goes with it.

## Roadmap

- Workouts on Garmin watches, through intervals.icu.
- Live tests of the intervals.icu, Garmin and Polar connectors (so far on saved answers).
- Other sports (gym heart rate, climbing…) from activity files too.
- Tested with more agents.

## Not medical advice

The plans follow common endurance-training practice. Listen to your body, and see a professional for pain or illness.

## License

[MIT](LICENSE)
