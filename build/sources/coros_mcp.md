# COROS MCP: the agent's steps

Quirks of the server (call limits, the 7-day HRV chunks, 50 FIT files a day): `docs/sources.md` → COROS MCP.
Snapshot formats: `schemas/`. More than 30 days since the last `coros_*.json`? The training load beyond 30 days is lost
(the MCP only returns the last 30): tell the athlete.

## fit_files

Each new run's original file → `$SPORTS_CACHE_DIR/fit/<run id>.fit` (the id the run has in `runs_*.json`).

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
