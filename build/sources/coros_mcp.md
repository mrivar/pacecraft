# COROS MCP: the agent's steps

Quirks of the server (call limits, the 7-day HRV chunks, 50 FIT files a day): `docs/sources.md` → COROS MCP.
Snapshot formats: `schemas/`. More than 30 days since the last `coros_*.json`? The training load beyond 30 days is lost
(the MCP only returns the last 30): tell the athlete.

## activities

New runs → `data/snapshots/runs_coros_<today>.json` with `"source": "coros"`. For athletes whose runs don't come from
Strava; with Strava's MCP also listed, a run Strava already brought keeps Strava's name and id (the first source to
bring a run owns it; metrics.py matches them by start time).

`coros.querySportRecords(startDate, endDate, sportTypeCodes=[100,101,102,103], limit=100)` from the last
`runs_coros_*` snapshot's date minus 30 days (renames come back), or from the history's last run the first time. Per
record: `id` = `coros-<labelId>`, `name` = the record's name (shown as "Location"; verbatim, emoji included; the
sport's name, e.g. "Outdoor Run", when it has none), `start_local` = `startTimestamp` in the athlete's timezone
(`config.json → timezone`, ISO without offset), `distance` in metres, `moving_time` = the duration in seconds,
`elapsed_time` = `endTimestamp − startTimestamp`, `avg_hr`, `coros_label_id` = the labelId, `tags` = []. No elevation
here: metrics.py takes it from the FIT file. Then `fit_files` for these runs.

## fit_files

Each new run's original file → `$SPORTS_CACHE_DIR/fit/<run id>.fit` (the id the run has in its runs snapshot:
`coros-<labelId>` for COROS's own run list, Strava's id for Strava's). Skip a run that already has a file there.

`coros.querySportRecords(startDate, endDate, sportTypeCodes=[100,101,102,103])` → match each new run by start time →
`coros.queryActivityFitFileDownloadUrls(labelId, sportType=100)`, **one call per run** → `curl -f --retry 3`.
Limit: 50 a day. A run with no match (another device) keeps its summary row only.

## training_effect

For every new run and every session of a load sport (`config.json → sports.load`, e.g. football) →
`data/snapshots/coros_te_<today>.json`.

`coros.getActivityDetail(labelId, sportType)` → `{label_id, sport, start_ts, load, aerobic_te, anaerobic_te, focus}`.
Team sports may be recorded in another mode (no GPS): match them by name too and write them under the load sport's
code. Skip TE 0.0 / 0.0 (imports). Their FIT files → `$SPORTS_CACHE_DIR/fit_other/<labelId>.fit` (the real sport
code in the download call).

## other_sports

Gym heart rate and the other sports → `data/snapshots/coros_other_<today>.json`.

`coros.querySportRecords` since the last `coros_other` date for strength and the other sports in
`config.json → sports.coros` (one call): `{label_id, sport, start_ts, end_ts, avg_hr, sets, name}`. For each new
strength record with sets, its FIT → `$SPORTS_CACHE_DIR/fit_strength/<labelId>.fit`; each new climbing record →
`fit_climb/<labelId>.fit`.

## wellness

Daily health → `data/snapshots/coros_<today>.json`.

`queryDailyHealthData(days=N)`, `queryRestingHeartRate(days=N)`, `querySleepHrv` in **7-day chunks** (keep only the
daily assessment: avg, normal range, baseline; don't copy the time series), `queryTrainingLoadAssessment(days=30)`,
`queryFitnessAssessmentOverview`. From the last snapshot's last day, overlapping a day or two. Values as they are;
missing ones omitted, never 0. Dates are wake-up days.

## workouts_out

Not part of a refresh: the run review puts planned sessions on the watch
(`skills/sports-run-review/references/coros-workouts.md`), always after the athlete's yes.
