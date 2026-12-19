---
name: sports-setup
description: pacecraft skill. Say "Set me up" / "the archive is here" - Welcome and set up a new athlete - explain what pacecraft does and the steps ahead, start the run-history download first, ask the essentials a few at a time, connect their apps, pull their recent runs so the pages work the same day, estimate heart-rate zones, and end with what they came for (usually a first plan, via sports-plan). Keeps a setup page (guide.html) current and can be resumed. Use when the user asks to set up, install or start pacecraft, when there is no config.json in the project folder (whatever they asked for), when data/setup.json is not done, or when they changed watch or phone or their runs stopped coming in (step 2: the route).
argument-hint: "[what they want, e.g. 'a plan for the Valencia half']"
---

Set up the project folder (this repo, or `SPORTS_ROOT`) for a new athlete. Whatever they asked for ("make me a
plan", "how's my running?") is **where setup ends, not a reason to stop**: never answer "you need to set up first"
and wait; welcome them and start. Read `AGENTS.md`, `docs/setup.md` (the questions and where each answer goes) and
`docs/config.md` first.

**Resuming?** If `data/setup.json` exists and isn't `done`, read it, check what changed on disk
(`python3 build/guide.py` rewrites the page), open the page for them (below), say in one line where things stand and go on from the first step
not done. The usual reason to come back: the Strava archive arrived (step 6).

## How to talk

- **Short messages.** One step at a time, each with what it's for in a sentence. Never paste skill text or file
  lists at the athlete.
- **At most three questions at a time**, each with a default they can take with "ok" (multiple choice where the
  agent supports it). Skip anything the data or an earlier answer already settles.
- **Say how much each thing matters**, with the labels the setup page uses: **required** (pacecraft can't work
  without it: a run history, the essential questions, zones), **recommended** (works without, much better with: the
  Strava MCP, a plan), **optional** (only if they use it: COROS, intervals.icu, a gym app, the later questions). Never
  make an optional app sound needed; one line per app is enough ("a gym app, optional: only if you log the gym").
- **Say who does what:** things only they can do (request the archive, sign in to an app, paste a key) are asked
  for clearly, with the exact clicks; everything else you do, and you say when it's done.
- **Keep `data/setup.json` current** (`schemas/setup.json`) after every step and run `python3 build/guide.py`.
  guide.html is the setup map: the steps, who does each, where each stands, and what they can ask once set up.
  After setup it stays as their guide, behind the "?" (during setup "Setup n/6") at the top of every page.
- **Open it for them; don't just name it.** At the welcome, when setup resumes, when the history arrives and at the
  end, open guide.html in their browser with `python3 build/open_page.py guide.html` (never `xdg-open` / `open` /
  `start` directly: they use the app that owns .html files, often an editor) and say so in
  one line ("I've opened the setup page in your browser: it shows where we are"). Opening a local page is harmless,
  so don't ask first. If it can't be opened (a remote machine, no browser), give the full path instead.

## 0. Welcome (first message)

Before any tool output, in about ten lines:
1. What pacecraft is: a coach that lives in this folder; you (the agent) read their runs, build a plan with them,
   review it each week; the pages show the reasoning; their data stays on their machine.
2. The route, as a numbered list: run history → apps → a few questions → heart-rate zones → pages → their plan
   (or whatever they asked for). About 20 minutes of their time; the Strava archive takes Strava a few hours, and
   they don't have to wait for it.
3. What they asked for, repeated back: "at the end we build your plan for …".
4. The first two questions, and nothing else: **(a)** Do they use Strava (and since when), or only a watch's app
   (which brand)? **(b)** What do they want from their running: the race or goal, and its date if there is one.

Then write `data/setup.json` (`started`, `asked`), build the page (`python3 build/guide.py`) and open it.

## 1. Start the history download (minute one)

The archive is the slow part, so it starts first:
- **Strava:** ask them to request it now: Strava (web) → Settings → My Account → *Download or Delete Your Account* →
  *Request your archive*. Strava emails a link, usually within a few hours. Record `history.requested`.
- **No Strava:** the watch's own export into `activity-files/` (Garmin: account data export; COROS, Suunto: their
  bulk export; any FIT / GPX / TCX). If they have it already: `cd build && python3 import_files.py` shows how many runs
  it found (docs/integrations.md → Without Strava).
- Already have the archive: unzip into `strava-export/` (`activities.csv` + `activities/`), or point
  `STRAVA_EXPORT_DIR` at it.

## 1b. Where their data lives (recommended)

Only when the project folder is a plain clone of pacecraft (the engine's own folder; not when the engine is already
a submodule of their project). Ask early, while little is written, in one question:

> Your plan and training history will be ignored by git in this folder: that keeps pacecraft's updates from ever
> clashing with them, but it also means they aren't backed up. Recommended: I move them into a folder of their own
> (say `../my-running`), a git repo with pacecraft inside it as `engine/`. Updates still never clash, and your
> history is versioned. Do that? (default: yes, `../my-running`)

- **Yes:** `python3 build/make_project.py <folder>`, show them what it will do, then `--go`. From then on run
  everything from the new folder (`cd <folder>`; commands as `engine/build/…`); setup goes on there in this same
  conversation. Next time they open the agent in the new folder. It refuses if the clone has engine changes that
  exist nowhere else: say which, and leave it for later. It doesn't commit: offer the first commit at the end of
  setup, and a **private** remote (e.g. `gh repo create <name> --private --source <folder>`) only with their yes.
  Their old clone now holds only the engine: tell them they can delete it once the new folder works (never delete
  it yourself). `backup: "git"` in `data/setup.json`.
- **No:** `backup: "no"`; the setup page shows the step as skipped, and "back up my data" does it any time later.

## 2. Connect the apps: the route for new runs

Ask three things at once: **which watch** (or phone only), **iPhone or Android**, and **do they pay for Strava**. Then
`python3 build/routes.py <watch> --phone <ios|android> --strava <yes|no>` lists the ways in, best first: what each
brings, what it costs, whether it's automatic, and the steps (who does each). Show the first two or three in a few
lines each and recommend the first; mention when one is unofficial or by hand. Strava's paid MCP is never presented
as needed: without it, a route brings new runs (docs/integrations.md → Strava since June 2026).

Once they pick: record `data/setup.json → devices` (`watch`, `phone`, `strava_subscription`, `route`), rebuild the
setup page (it shows the route as a checklist) and walk the steps one at a time: theirs with the exact clicks, yours
done and said. Steps marked "check" come from forums or app listings: say so ("the menu may be named a little
differently"). **Signing in with a password or a browser consent** (`connectors.py pull polar --authorize`,
`pull garmin_unofficial --login`): the athlete runs it in a terminal of their own; never ask for or type a password.
Write the route's `config.json → sources` (`python3 build/routes.py --route <id> --strava <yes|no>` prints it) and
`python3 build/connectors.py check`. **The route's check** (`after:` in routes.py): once a run has come through,
`python3 build/connectors.py check-run`; "fine" → `devices.checked: true`; "coarse" or "no heart rate" → say what it
means (the heart-rate pages need detail the route doesn't give) and offer the next route. Anything left to do (a run
to record first) goes in `later`. Same procedure, any time later, when they change watch or runs stop coming in.

Then the other apps, only what the first pages need now; the rest goes to `later`. Check each with a cheap call before
relying on it, and record it in `connections`:
- **Strava MCP** (needs a Strava subscription): `get_athlete_profile`. Not connected: in Claude Code,
  `claude mcp add --transport http strava https://mcp.strava.com/mcp`, then `/mcp` to sign in (SETUP.md → Connect
  the MCP servers); a new MCP server may need the agent restarted: say so, and that setup resumes where it was.
- **COROS MCP** (COROS watches): `queryUserInfo`. Gives FIT files with heart rate, recovery, workouts on the watch.
- **The gym** (only if they lift): where do they log it? `python3 build/routes.py --gym` lists the options (Hevy,
  Strong, Fitbod, JEFIT, Strava with a subscription (sessions logged there or sent there by an app), or the watch's
  strength mode with no app); `routes.py --gym <app> --pro <yes|no>` gives the
  connector (`--pro`: Hevy Pro, which lets Hevy's API bring sessions by itself; without it, the app's CSV export) and the
  steps. Record `data/setup.json → devices.gym` (the app, or `none`), write `config.json → sources.strength`, walk the
  steps, then `python3 build/strength_log.py` to show what came in. An export means re-exporting now and then: say so.
  Weights and names are read as the app writes them: set the app to English before exporting.
- Keys a route or app needs (`HEVY_API_KEY`, `INTERVALS_API_KEY`, `GARMIN_API_KEY`, `POLAR_ACCESS_TOKEN`) come with
  its steps. Keys go where the agent sees them (Claude Code: `.claude/settings.local.json → env`), never in a file
  that's committed.
- `python3 --version` ≥ 3.12, quietly; only mention it if it fails.

## 3. The essentials

`docs/setup.md` → The essentials: their running now, goal, races, days, health, other sports and gym, watch and
apps. Some are already answered (steps 0–2); ask the rest, three at a time. Everything in docs/setup.md → Later
gets its default now and is listed on the setup page; mention once that they can change any of it whenever they
like. Pain or injuries they mention: logged as observations now (`docs/coaching.md` → Pain: ask, log, follow up).

Summarise what you understood in a few lines and let them correct it. Then write:
- `config.json` from `config.example.json`: timezone, units, `sources` for what's connected (`docs/connectors.md`;
  `python3 build/connectors.py check`), `sports` for their other
  sports, `data_sources`; `hr` from what they know, else placeholders (max 190, LTHR 170, LT1 148, threshold
  300 s/km) with `hr.note` saying so (`zones: "placeholder"`). `python3 build/validate.py config.json`.
- `ATHLETE.md` with the sections in docs/setup.md → Then; goal races in `data/races.json → goals`.

## 4. Recent runs and the first pages (same day)

Don't wait for the archive:
- **Strava MCP:** `list_activities(range_start = 16 weeks back, include_tags=true, first=100)` (page if needed), keep
  `sport_type == "Run"` → `data/snapshots/runs_strava_<today>.json` (the refresh format:
  `python3 build/connectors.py show strava_mcp activities`). Summaries only: distances, times, names, but no heart rate.
- **COROS:** also download the FIT files of those runs (`connectors.py show coros_mcp fit_files`; 50 a day): they carry heart rate,
  so zones and the HR pages work before the archive arrives.
- **A script route** (intervals.icu, Garmin, Polar, a folder): `refresh.py` pulls them itself; the first pull reaches
  back to the history's last run, or 120 days without one (Polar: 30).
- `cd build && python3 refresh.py`. Pages that need heart rate show a "waiting for your data" note until it comes.
  Open the overview with them and say in two lines what it shows now and what fills in later.

## 5. Heart-rate zones

**From their runs, when the data allows** (runs with HR: COROS FIT files, activity files or the archive):
`docs/setup.md` → Settings from the data (max HR, LTHR, LT1, zones, threshold pace, the reference HR). Show the
numbers with the evidence in a short table and let them correct it. With only a few weeks of data, mark it
`zones: "provisional"` and put "re-estimate zones from the full history" in `later`.

**When the data can't give them** (no HR recorded, no archive yet without COROS, or no hard efforts to read a
threshold from: say which), ask, in this order, and stop at the first they can answer:
1. **Zones they already have:** from their watch or its app (Garmin, COROS, Polar, Apple…), a lab test or a coach;
   or Strava's own zones (`get_athlete_zones`) if they set them. → `python3 build/zones.py --zones <Z1–Z4 tops>`
   (or `--lthr N` when they know a threshold HR).
2. **A 30-minute test run** (`docs/setup.md` → Settings from the data): rested, alone, as hard as they can hold for
   30 minutes; the average HR of the last 20 minutes ≈ LTHR. Offer it as the first hard session of the plan; until
   then use 3. → `zones.py --test30 N` once done.
3. **A max HR they trust** (a hard race finish they remember), else **their age**: rough, labelled as such.
   → `zones.py --max N` / `--age N`.

Add `--rest N` if they know their resting HR, show the result in the same short table with where it came from and
how sure it is, and once they agree, `zones.py … --write` (writes `config.json → hr` with its note, and
`data/setup.json → zones`). Estimates from 2–3 go in `later`: "replace the zones with the test or the runs' HR".
Then validate and rebuild.

## 6. When the history arrives

(Often a later session: the athlete says "the archive is here".) Unzip it into `strava-export/` (or files into
`activity-files/`), `cd build && python3 refresh.py` (extract takes a few minutes for years of runs), then:
re-estimate the zones from the whole history (step 5, now `zones: "data"`); past races: propose the runs named or
tagged as races and confirm them in `races.json`; if the plan was built on provisional numbers, check it still fits
(`python3 build/plan_start.py`) and say whether anything changes.

## 7. What they came for

Usually a plan: run the `sports-plan` skill now, with what setup already learnt (don't ask again). Otherwise do
what they asked. Then:
- if they chose the backup (step 1b): offer the first commit now (`git add -A && git commit`), and a private remote;
- mark `done: true` in `data/setup.json` once the essentials, the zones (provisional is fine) and their request are
  done; anything still waiting stays in `later`;
- rebuild and open guide.html: it's now their guide. Tell them how a normal week goes, in three lines ("update my
  pages", "how did the week go?" for the weekly review, pain reported any day), and that the "?" at the top of every
  page lists everything they can ask.

Don't commit anything unless the user asks.
