# Agent instructions: running analysis pages and coaching

This project turns an athlete's own data (Strava runs, optionally watch physiology and gym logs) into self-contained
HTML pages, and keeps a training plan that an AI agent reviews and adjusts with the athlete. It works with any agent
that can read files, run Python and call MCP servers.

**First: is this project set up?** If there's no `config.json` in the project folder, or `data/setup.json` exists
and isn't `done`, run the `sports-setup` skill **whatever the athlete asked for**, and keep their request as where
setup ends ("make me a plan" → setup, then the plan). Never stop at "you need to set up first".

**Asked for help** ("help", "what can I do?", "how does this work?"): answer with what they can ask, from
`python3 build/guide.py --list` (the same list as guide.html), in a few lines and in their words, not file names or
scripts; then open guide.html for the rest. **Opening any page:** `python3 build/open_page.py <page>.html`, which uses the
web browser; `xdg-open` / `open` / `start` use whatever app owns .html files, often an editor.

**"Back up my data"** (their files only live in a plain clone, ignored by git): `python3 build/make_project.py
<folder>` moves them into a git repo of their own with pacecraft as a submodule (`skills/sports-setup` → step 1b).

**Read the athlete file first** (`ATHLETE.md` in the project folder, or the name in `config.json → athlete_file`). It holds their context: goals, constraints, injuries,
decisions and the reasons for them, their accounts and habits. Where it differs from these generic instructions, it
wins. Then use the docs below as needed.

| Doc | What |
|---|---|
| [docs/pages.md](docs/pages.md) | what each page shows |
| [docs/metrics.md](docs/metrics.md) | how every number is computed (run types, pace at the reference HR, drift, load buckets, weekly score, race rating…) |
| [docs/config.md](docs/config.md) | `config.json`: the athlete's settings, modules, environment variables |
| [docs/data.md](docs/data.md) | every data file and snapshot, who writes it, its format |
| [docs/connectors.md](docs/connectors.md) | connectors: where each kind of data comes from (`config.json → sources`), the contract, writing one |
| [docs/integrations.md](docs/integrations.md) | every data source, what works with each watch, what's planned |
| [docs/sources.md](docs/sources.md) | Strava, COROS, Hevy in practice: calls, limits, quirks |
| [docs/customising.md](docs/customising.md) | where each change the athlete asks for goes; logged local changes to the engine |
| [docs/plugins.md](docs/plugins.md) | personal content: insights, slots, plugins |
| [docs/coaching.md](docs/coaching.md) | the coaching method the review skills follow: evidence first, principles with their research, injury-prevention strength, adjustment rules |
| [docs/setup.md](docs/setup.md) | the setup interview: what a new athlete is asked (the essentials first, the rest with defaults) and where each answer goes |
| [docs/server.md](docs/server.md) | server mode: the pages on a server, opened from anywhere, with a Refresh button (scripts, or the agent) |
| [docs/calendar.md](docs/calendar.md) | the plan in the athlete's calendar app: the events, a calendar of its own, results, the ways in (download now; CalDAV, Google and a feed planned) |

## Principles

- **The agent pulls data and decides; scripts do everything else.** Each source is a connector (`build/sources/`);
  only MCP servers need an agent: it writes their results as snapshot JSON files (formats in `schemas/`), then runs
  `build/refresh.py`, which pulls the plain APIs itself.
- **Nothing about the athlete lives in the engine** (`build/`): settings in `config.json`, everything else in `data/`
  and personal plugins.
- **Stdlib Python 3.12, no packages; pages without external dependencies** (no CDN, no JS libraries).
- Generated files (`*.html`, `assets/`, `data/runs.json`, `activities.json`, `strength.json`, `load.json`,
  `health.json`, `v150_*.json`) are never edited by hand: the next build rewrites them.
- **Advice rests on research** (docs/coaching.md → Evidence first): cite what it rests on, say how strong it is
  (solid / mixed / indirect / rule of thumb), and look up and check the research before advising on anything the doc
  doesn't cover. Never cite from memory unchecked.
- **Pain mentioned in any conversation is logged** as an observation the same day and followed up at the next
  reviews (docs/coaching.md → Pain: ask, log, follow up). The coach also asks about it at every review.
- Ask before anything that writes to the athlete's accounts (watch calendar, Hevy routines): propose, discuss, then
  send once they say yes.

## Skills

The procedures for the recurring jobs. When the athlete asks for one of these (in any words), **read its `SKILL.md`
and follow it step by step**; its paths are relative to the engine. Claude Code also lists them as commands
(`/sports-refresh`…, through `.claude/skills`); other agents start here.

| The athlete says | Follow |
|---|---|
| “Set me up”, “the archive is here”, “I changed watch”, “my runs stopped coming in”; or no `config.json` yet | [skills/sports-setup/SKILL.md](skills/sports-setup/SKILL.md) |
| “I want a plan for …”, a new goal, start over | [skills/sports-plan/SKILL.md](skills/sports-plan/SKILL.md) |
| “Update my pages”, sync the watch or Strava, before any review | [skills/sports-refresh/SKILL.md](skills/sports-refresh/SKILL.md) |
| “How did the week go?”, “my calf hurts”, “I finished my race”, missed runs, put sessions on the watch | [skills/sports-run-review/SKILL.md](skills/sports-run-review/SKILL.md) |
| “How's the gym going?”, change the strength plan | [skills/sports-strength-review/SKILL.md](skills/sports-strength-review/SKILL.md) |
| “Put my pages on a server”, a Refresh button, reach them from anywhere | [skills/sports-server/SKILL.md](skills/sports-server/SKILL.md) |
| “Update pacecraft”, pull the latest version | [skills/sports-upgrade/SKILL.md](skills/sports-upgrade/SKILL.md) |

A new skill goes in this table and in `build/guide.py → ASK` (the build warns when one is missing).

## Layout

```
AGENTS.md            this file          ATHLETE.md  the athlete's context (config.json → athlete_file)
Makefile             shortcuts for the commands run by hand (`make` lists them; each is one build/ script)
config.json          the athlete's settings (docs/config.md)
data/                inputs and generated data (docs/data.md); data/snapshots/ = raw pulls
plugins/             the athlete's personal plugins (docs/plugins.md)
examples/            plugins and a script to copy and adapt: daily scores, skill progressions, Habitify (docs/plugins.md → Examples)
schemas/             JSON Schemas of every file an agent or the athlete writes
docs/                the docs above
skills/              procedures (any agent): setup, plan, refresh, run review, strength review, upgrade, server
build/
  refresh.py         after the MCP pulls: validate → script connectors → extra scripts → extract → metrics → build
  connectors.py      the connectors: list, this project's refresh plan, an agent connector's steps, check, pull one,
                     check-run (is a route's heart rate detailed enough?)
  sources/           one connector per source (docs/connectors.md): strava_archive, files, folder (folders that fill
                     themselves), strava_mcp (+ .md: the agent's steps; _strava_strength: its gym sets → strength snapshots), coros_mcp (+ .md), hevy (Hevy API → strength snapshots),
                     hevy_csv / strong_csv / fitbod_csv / jefit_csv (gym apps' exports in strength-files/),
                     watch_strength (the watch's strength recordings), intervals (runs, files, shoes, wellness),
                     garmin (Garmin's personal API), polar (AccessLink),
                     garmin_unofficial (opt-in: needs pip install garminconnect); _common.py: what they share
  snapshots.py       the snapshot kinds: file names (and older names still read) and schemas
  strength_log.py    the gym log: every strength connector's snapshots merged (overrides, deletions, the same session from two apps)
  exercises.py       an exercise's muscles, equipment and set type from its name, for apps that don't say
  phases.py          the plan's phases: names, load targets and leg prescription of any phase, with their fallbacks
  check_pages.py     every page on a demo athlete with data missing (no heart rate…) or an unusual plan (own phase names…)
                     (demo/athletes.py: what can be changed on the demo athlete, the options of --with, the base athlete kept for the day)
  check_strength.py  the strength connectors end to end on sample exports (strength_samples.py writes them)
  routes.py          the ways in for each watch and phone, and the other apps (gym included: --gym) (sources/routes.json)
  validate.py        inputs against schemas/
  check_same.py      regression check: outputs vs a saved folder or a git commit
  import_files.py    no Strava archive: activity-files/ (FIT / GPX / TCX, zips) → the archive's table
  streams.py         FIT / TCX / GPX → time streams
  extract.py         Strava export + watch FIT files → per-run streams in $SPORTS_CACHE_DIR
  streets.py         the streets behind a race's map, from OpenStreetMap once per area (--fetch; races only) → $SPORTS_CACHE_DIR/streets/
  metrics.py         streams + snapshots → data/runs.json, activities.json, strength.json
  build.py           data/ → the pages (runs the modules in build/pages/), data/load.json, health.json
  calendar_sync.py   the plan as calendar events → assets/plan.ics (+ data/calendar_state.json), docs/calendar.md
  pages/             common (data, helpers, slots, plugins), weeks, no_runs (before the first run), one module per page (run = run.html and its data files)
  config.py          config.json → constants          template.py  header, CSS, chart library
  fit_lite.py        stdlib FIT decoder
  strava_export.py   activity files of the Strava archive (activities.zip or the unzipped activities/ folder)
  fit_set_sport.py   change a FIT file's sport        scan_personal.py  personal-data check before publishing
  guide.py           guide.html: the setup checklist while setting up, then the athlete's guide (what to ask; every skill must be in its ASK list)
  open_page.py       open a page in the web browser (not the app that owns .html files)
  serve.py           server mode: serves the pages with a Refresh button (refresh.py, or the agent), docs/server.md
  settings.py        server mode's Settings dialog: the keys it may change, checks, config.json's layout, the change log
  settings_ui.js/.css  the dialog itself (served by serve.py, loaded by the header's gear button)
  make_project.py    a plain clone → the athlete's own git repo with pacecraft as a submodule (their data versioned)
  zones.py           HR zones from what the athlete knows (watch zones, LTHR, a 30-min test, max HR, age) when the runs can't give them
  plan_start.py      the last 12 weeks in one table: where a new plan starts (sports-plan)
  v150_compare.py, climb_fit.py   test benches for model choices (docs/metrics.md)
```

The project folder (config.json, data/, the pages) is found by itself: this folder, or its parent when pacecraft sits
inside a project as a subfolder such as `engine/` (a git submodule: commands then run as `engine/build/…`).
`SPORTS_ROOT=<project folder>` points the engine at any other folder. The Strava archive goes in
`strava-export/` (no Strava: a watch's activity files in `activity-files/`, docs/integrations.md) and the stream cache in `.cache/` (both in the project folder, ignored by git) unless
`STRAVA_EXPORT_DIR` / `SPORTS_CACHE_DIR` say otherwise. A new athlete: the `sports-setup` skill ([docs/setup.md](docs/setup.md)); a new plan: `sports-plan`.

## Refresh ("update the pages")

1. **What comes from where:** `config.json → sources` names a connector per kind of data (`docs/connectors.md`).
   `python3 build/connectors.py plan` lists this project's refresh in order.
2. **The agent's pulls** (MCP connectors: Strava, COROS): for each `agent:` line of the plan,
   `python3 build/connectors.py show <connector> <capability>` and follow it. It writes snapshots in `data/snapshots/`
   (`runs_<connector>_<today>.json`, `gear_…`, `coros_…`; formats in `schemas/`). Runs: the last 30 days, not just since the last
   snapshot (renamed or re-tagged runs are re-sent); names verbatim.
3. **FIT files** go to `$SPORTS_CACHE_DIR/fit/<run id>.fit`; COROS: 50 a day.
4. **Health:** missing values omitted, never 0. COROS's training load: last 30 days only, pull at least monthly.
5. **Script connectors** (Hevy, intervals.icu) need no agent: `refresh.py` runs them in the next step.
6. `cd build && python3 refresh.py`. A snapshot that fails its schema stops it before anything is built.
7. New races (`races.json` entries with `confirmed: false`): ask the athlete.
8. **Look at the pages:** render each in headless Chrome (light, dark, ~390 px wide) and look at the screenshots: most
   defects are visual (axis ticks, label collisions, empty charts).

The detailed checklist is `skills/sports-refresh/SKILL.md`; the athlete file may add steps.

## The athlete asks for a change

"Show X", "drop Y", "add my pain score": put it at the first level of [docs/customising.md](docs/customising.md)
that can do it: `config.json`, then `data/` (insights included), then a plugin. Only when none can, change the
engine as a **logged local change** (a `local: …` commit on the `local` branch plus a `LOCAL_CHANGES.md` entry), so
`skills/sports-upgrade` can carry it to the next version. Something other athletes would want: offer it as a pull
request too.

## Changing the engine

Before a change, `python3 build/check_same.py --save <folder>`; after it, rebuild and
`python3 build/check_same.py --against <folder>`: every difference must be one you meant. A change to the strength
connectors: `python3 build/check_strength.py` too; to a page, metrics.py or phases.py: `python3 build/check_pages.py`.

**Show every new feature or fix on a demo athlete**, not only on the real data: add a `Scenario` to
`build/check_pages.py` for the case it's about (a fix: one that fails before it), run them all, then
`python3 build/check_pages.py --show <scenario>` builds that athlete in `demo/scenarios/` and opens its pages, for the
user to see how it looks. Then look at the pages yourself too (light, dark, ~390 px wide).
To try a combination without writing a scenario: `python3 build/check_pages.py --with runs=1 hr=none` (`--options` lists
them; `--show <scenario> --with …` starts from a scenario), or pick it on a page: `make demo-studio`
(`demo/studio.py`), where a reload shows an edit to the engine. A new option goes in `demo/athletes.py → OPTIONS`.
Scenarios sit in `GROUPS`, from the least the athlete has to the most, with a title for people; give one its `options=`
when the options can say it, so the studio can load them.
Also build with the athlete's plugins off (`SPORTS_CONFIG`) and in imperial units when the change touches text or
numbers.

## Conventions

- **Texts on the pages:** generic explanations live in the page modules; anything about the athlete goes in data or
  a plugin (docs/plugins.md). Any sentence quoting data is computed, not typed.
- **Chart tooltips for single activities:** title = the activity's name, line under it = date · distance · pace
  (`run_sub()` / `when_txt()`), then the value with its label. Races show date · finish time, gym sessions date ·
  minutes. Daily and weekly series keep the date as title.
- **Charts** follow the dataviz rules: one axis per chart, thin marks, a validated palette, legends and direct
  labels, tooltips, light and dark.
- **Week notes** (`plan.json → weeks[].note`, shown under the week): only what the week's grid can't show:
  conditions and fallbacks, cues that don't fit the session text, and decisions with a short reason. When the reason
  comes from a review, set `note_review` to that review's date. Leave out what the grid already says. Labels like
  peak / taper / recovery go in `label`; race-day pacing in `races.json → goals[].plan`. Plain sentences that read on
  their own. A one-idea note stays a plain string; once a note holds two or more ideas, write it as labelled points
  `[{k, v}]` (`v` a string, or a list of sub-points; `**bold**` allowed), one idea per point, with these labels in this
  order when they apply: **Key session** (the session that matters and how to judge it), **Adjusted** (what differs
  from the template and why), **Legs**, **If** (conditions and fallbacks), **Body** (`Body · knee`, `Body · shoulder`…).
- **Late-night sessions** (gym, other sports) started before `day_starts_h` count as the previous day, like sleep and
  HRV, dated by the wake-up day.
- **Sources** on every page for formulas and thresholds from outside, checked before they're added.
- Don't commit or push unless asked.
