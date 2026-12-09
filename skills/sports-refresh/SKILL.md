---
name: sports-refresh
description: Say "Update my pages" - Refresh the running pages with new data. Pulls new runs (Strava MCP), their FIT files, per-activity training effect, other sports, and HRV, resting HR, sleep and training load (COROS MCP) into dated snapshots, then runs build/refresh.py and checks the pages visually. Use whenever the user asks to update or refresh the sports / running / training pages, sync Strava or COROS, or before any training review. Not for changing the plan (that's sports-run-review).
argument-hint: "[optional: date range or 'health only']"
---

**No `config.json` yet** (or `data/setup.json` not done): run `sports-setup` instead, with this request as where it
ends.

Refresh the data of the project folder. **Read the athlete file first** (`ATHLETE.md`, or `config.json → athlete_file`) (their accounts, notes on their
data and any extra steps; it wins over this checklist), then `AGENTS.md`. Snapshot formats: `schemas/` and
`docs/data.md`; MCP quirks: `docs/sources.md`.

Data only. Coaching decisions belong to `sports-run-review`, which runs this first. Steps 2–5 need the COROS MCP
(`config.json → modules.recovery = "coros"`); without it, skip them. With `modules.recovery = "intervals"`, step 6's
`refresh.py` pulls the daily health itself (`INTERVALS_API_KEY`).

## 0. Preconditions

- The Strava archive is in `strava-export/` in the project folder, or where `STRAVA_EXPORT_DIR` points (without
  Strava: activity files in `activity-files/`; then step 1 is "ask for new files" and refresh.py imports them); the cache is
  `.cache/` in the project folder, or `SPORTS_CACHE_DIR` (written `$SPORTS_CACHE_DIR` below either way).
  `HEVY_API_KEY` must be set with the strength module. If something is missing, ask the user; never guess paths.
- The last refresh: the newest `data/snapshots/strava_runs_*.json` (its `range` end) and `coros_*.json` (its last
  `days[].date`). Pull from there to today, overlapping a day or two (later snapshots override earlier ones).
- More than 30 days since the last COROS snapshot? Training load beyond 30 days is lost (the MCP only returns the last
  30): tell the user.

## 1. New runs → `strava_runs_<today>.json`

`strava.list_activities(range_start = 30 days back, include_tags=true, first=100)`, keep `sport_type == "Run"`.
Fields: id, name, start_local, distance, moving_time, elapsed_time, elevation_gain, relative_effort, tags,
coros_label_id, gear_id (null if none). **Names verbatim**, emoji included. **Renames and re-tagged shoes:** compare
each run's name and `gear_id` with the newest snapshot holding its id; any that differ go into today's snapshot too,
with the full row (later snapshots override by id); say so in `notes`. Don't edit older snapshots.
**Shoes:** when a total, name or retired flag changed, or a `gear_id` isn't in the shoe list (a new pair):
`strava.get_gear(gear_types=["Shoe"])` → `strava_gear_<today>.json`. Report any active shoe past
`config.json → shoes.limit_km` (or newly past `warn_km`).
Note other sports in the report (the run review needs them); they're picked up in steps 3–4.

## 2. FIT files → `$SPORTS_CACHE_DIR/fit/<strava_id>.fit`

`coros.querySportRecords(startDate, endDate, sportTypeCodes=[100,101,102,103])` → match each new run by start time →
`coros.queryActivityFitFileDownloadUrls(labelId, sportType=100)`, **one call per run** → `curl -f --retry 3`. Limit:
50 a day. A run with no match (another device) keeps its summary row only.

## 3. Training effect + load sports → `coros_te_<today>.json`

For every new run and every session of a load sport (`config.json → sports.load`, e.g. football):
`coros.getActivityDetail(labelId, sportType)` → `{label_id, sport, start_ts, load, aerobic_te, anaerobic_te, focus}`.
Team sports may be recorded in another mode (no GPS): match them by name too and write them under the load sport's
code. Skip TE 0.0 / 0.0 (imports). Their FIT files → `$SPORTS_CACHE_DIR/fit_other/<labelId>.fit` (the real sport code
in the download call).

## 4. Gym HR + other sports → `coros_other_<today>.json`

`coros.querySportRecords` since the last `coros_other` date for strength and the other sports in
`config.json → sports.coros` (one call): `{label_id, sport, start_ts, end_ts, avg_hr, sets, name}`. For each new
strength record with sets, its FIT → `fit_strength/<labelId>.fit`; each new climbing record → `fit_climb/<labelId>.fit`.
Then `strava.search_activities` for those sports since the last `strava_other` date → `strava_other_<today>.json`
(names and Strava ids).

## 5. Health → `coros_<today>.json`

`queryDailyHealthData(days=N)`, `queryRestingHeartRate(days=N)`, `querySleepHrv` in **7-day chunks** (keep only the
daily assessment: avg, normal range, baseline; don't copy the time series), `queryTrainingLoadAssessment(days=30)`,
`queryFitnessAssessmentOverview`. Values as they are; missing ones omitted, never 0. Dates are wake-up days.

## 6. Build

```bash
cd build && python3 refresh.py
```

It validates every snapshot first (fix one that fails and rerun), pulls Hevy and runs the athlete's extra scripts
(`config.json → refresh`; a failed API pull is reported and the last one used), then extract, metrics, build.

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
