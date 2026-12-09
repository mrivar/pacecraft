---
name: sports-setup
description: Set up pacecraft for a new athlete - check the tools, ask about the athlete, estimate heart-rate zones and threshold pace from their data, write config.json and ATHLETE.md, pull recent runs and build the pages for the first time. Use when the user asks to set up, install or start pacecraft, or when there is no config.json in the project folder.
---

Set up the project folder (this repo, or `SPORTS_ROOT`). Read `AGENTS.md` and `docs/config.md` first. Go step by
step and tell the user what each step is for; ask before anything that writes to their accounts.

## 1. Check the tools

- `python3 --version` ≥ 3.12.
- The Strava archive: unzipped in `strava-export/` in the project folder (`activities.csv` + the `activities/`
  folder), or wherever `STRAVA_EXPORT_DIR` points. Not there yet: explain how to request it (SETUP.md) and wait; it can
  take Strava a few hours to send. No Strava account: the watch's own export (or any FIT / GPX / TCX files) in
  `activity-files/` instead; `cd build && python3 import_files.py` shows how many runs it found (docs/integrations.md
  → Without Strava). The stream cache defaults to `.cache/` (or `SPORTS_CACHE_DIR`).
- MCP servers: try a cheap call on each (`strava.get_athlete_profile`; `coros.queryUserInfo` if the user has a COROS
  watch). Not connected: point to SETUP.md → Connect the MCP servers and wait.
- Hevy: only if the user logs their gym sessions there; `HEVY_API_KEY` set.
- intervals.icu: only for recovery from a non-COROS watch (or Oura / WHOOP): `INTERVALS_API_KEY` set; check it with
  `cd build && python3 intervals.py --days 7` (a 401 / 403 = wrong key; "no wellness days" = intervals.icu isn't
  receiving the watch's wellness yet: its Settings → connect the watch).

## 2. The interview

Follow `docs/setup.md`: you, sports to track, apps and devices (and which to connect now), goals, races and
competitions, availability and constraints, health, how to work together. A few questions at a time, with defaults;
skip what the data or an earlier answer already settles; summarise what you understood before writing anything.
Connect and check each app the athlete wants now (step 1) before relying on it.

## 3. Settings from the data

The scripts need a `config.json`: first write a provisional one (timezone; `hr` and `threshold_pace_s_per_km` from what
the athlete knows, else rough placeholders such as max 190, LTHR 170, LT1 148, threshold 300 s/km, marked as such in
`hr.note`). Run `python3 build/extract.py` (streams from the archive into the cache; it can take a few minutes), then
`python3 build/metrics.py`, and estimate from the runs and races:
- **max HR:** the highest sustained 30 s HR in hard races or intervals (not single spikes);
- **LTHR:** the average of the last 20 min of a hard 10K, or ~95% of a hard half marathon's average; **LT1** ≈ 85–87%
  of LTHR (the least certain value: say so); resting HR from the watch (COROS `queryRestingHeartRate`) or ask;
- **zones** anchored on LTHR (Friel's running zones) with Z1 ending at LT1;
- **threshold pace:** from the watch (COROS fitness overview) or a recent 10K pace + ~5 s/km;
- **reference HR** for the aerobic-fitness trend (`hr.ref`, "pace at N bpm"): propose LT1 − 5 rounded down to a
  multiple of 5 and explain it in one line: a fixed, easy heart rate whose pace is followed over months; the exact
  number is a choice, not a research value; it must stay fixed (docs/metrics.md → `v150`). Check the athlete's easy
  runs have steady minutes within ±15 bpm of it; if most of their easy running sits well below, go lower.
Show the numbers with the evidence and let the user correct them. Then rewrite `config.json` (validate it:
`python3 build/validate.py config.json`), with `modules` for what they use and `sports` for other sports (see
`config.example.json`).

## 4. The athlete file

Write `ATHLETE.md` with the sections in `docs/setup.md` → Then (Context, Goals, Constraints, Strength, Health,
Preferences, Next steps, Decisions), including what the data showed in step 3. Short sections; every review reads it first, so keep it current. Add goal races to
`data/races.json → goals`.

## 5. First data and pages

Run the `sports-refresh` skill (recent runs since the archive, watch data if any), then look at the pages with the
user and explain what each shows (docs/pages.md). Past races: ask which runs were races and confirm them in
`races.json`. No plan yet: offer a first run review, which builds one with them.

Don't commit anything unless the user asks.

## 6. Before you finish

Tell the athlete how the coaching works day to day, in two or three sentences: a review each week (or when they ask),
and **pain reported any day, not only at reviews**: as soon as something hurts, even a little, they tell you; it is
logged as an observation and followed up at every review until it's gone (`docs/coaching.md` → Pain: ask, log,
follow up). Pain or injuries they mentioned in the interview are logged now, the same way.
