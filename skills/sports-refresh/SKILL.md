---
name: sports-refresh
description: pacecraft skill. Say "Update my pages" - Refresh the running pages with new data. Pulls new runs, their FIT files, shoes, other sports, training effect and daily health from the athlete's connectors (config.json → sources; Strava MCP, COROS MCP, intervals.icu, Hevy…) into dated snapshots, then runs build/refresh.py and checks the pages visually. Use whenever the user asks to update or refresh the sports / running / training pages, sync Strava or COROS, or before any training review. Not for changing the plan (that's sports-run-review).
argument-hint: "[optional: date range or 'health only']"
---

**No `config.json` yet** (or `data/setup.json` not done): run `sports-setup` instead, with this request as where it
ends.

Refresh the data of the project folder. **Read the athlete file first** (`ATHLETE.md`, or `config.json → athlete_file`) (their accounts, notes on their
data and any extra steps; it wins over this checklist), then `AGENTS.md`. Snapshot formats: `schemas/` and
`docs/data.md`; MCP quirks: `docs/sources.md`.

Data only. Coaching decisions belong to `sports-run-review`, which runs this first.

**Where each kind of data comes from is `config.json → sources`** (connectors: `build/sources/`,
`docs/connectors.md`). `python3 build/connectors.py plan` lists this project's refresh in order: what the agent pulls
itself (Strava's MCP, COROS's MCP…), what `refresh.py` pulls (Hevy, intervals.icu…) and what comes as files.

## 0. Preconditions

- The history is in `strava-export/` in the project folder, or where `STRAVA_EXPORT_DIR` points (without Strava:
  activity files in `activity-files/`; then ask whether there are new files to add, and refresh.py imports them); the
  cache is `.cache/` in the project folder, or `SPORTS_CACHE_DIR` (written `$SPORTS_CACHE_DIR` below either way).
- `python3 build/connectors.py plan` says no `problem:`. A script connector whose key isn't set is reported there: ask
  for the key (never guess one) or go on with the last pull and say so.
- The last refresh: the newest snapshot of each kind (`data/snapshots/`; runs: `runs_*.json`, or the older
  `strava_runs_*.json`). Pull from there to today, overlapping a day or two (later snapshots override earlier ones).

## 1–5. The agent's pulls

For each `agent:` line of the plan, in its order: `python3 build/connectors.py show <connector> <capability>` and
follow those steps (they name the calls, the snapshot to write and the server's quirks). Script and files lines are
for step 6. An MCP that isn't connected or fails: say so, skip its steps, and carry on with the rest.

## 6. Build

```bash
cd build && python3 refresh.py
```

It validates every snapshot first (fix one that fails and rerun), runs the script connectors (Hevy, intervals.icu…)
and the athlete's extra scripts (`config.json → refresh`; a failed pull is reported and the last one used), then
extract, metrics, build.

## 7. Races

New runs named like a race (`config.json → run_names.race`) or tagged `Race` are `type: race` in `runs.json`. Add
them to `data/races.json` with `confirmed: false` and ask the user the kind (road / trail) and whether they count for
the endurance model.

## 8. Look at the pages

`bash skills/sports-refresh/scripts/shot.sh <page> [width] [light|dark] [out-dir]` for every page, light and dark,
~390 px and ~1200 px wide, and **look at the screenshots**: empty charts, axis ticks, overlapping labels, tiles, the
current week, the header (one row when it fits, else a menu). Any console errors are printed by the script.

## 9. Report

Short: new runs (date, name, distance, median HR) and other sessions; leg sessions vs the programme; the load-balance
verdict from `data/load.json` (flag `low_sample`); notable health (HRV nights below range, resting HR +5, short sleep,
likely illness); planned vs actual for completed plan weeks; anything that failed or is missing.

Don't commit anything unless the user asks.
