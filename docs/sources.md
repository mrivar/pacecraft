# Data sources and their quirks

How each source behaves in practice. Which sources exist, what works with each watch and what's planned:
[integrations.md](integrations.md).

| Source | What | How |
|---|---|---|
| Strava bulk export | `activities.csv` + `activities.zip` (FIT / TCX / GPX, gzipped): the whole history | Strava → Settings → My account → Download or delete your account → request an archive; unzip it into `$STRAVA_EXPORT_DIR` (`activities.csv` + the `activities/` folder; a zipped `activities.zip` works too) |
| Strava MCP (`https://mcp.strava.com/mcp`, needs a Strava subscription) | activity list with tags (`Race`, `Workout`) and shoe (`gear_id`), shoes (`get_gear`), streams, athlete zones | the agent only |
| COROS MCP (`https://mcpeu.coros.com/mcp`, EU) | activities + original FIT files, HRV, resting HR, sleep, stress, training load, VO₂max / race predictions | the agent only; recovery module |
| Hevy API (`api.hevyapp.com/v1`, Hevy Pro) | every strength workout with exact sets; exercise templates give the muscle group. Source of truth for strength (watch copies have generic names and wrong weights) | `build/sources/hevy.py`, `HEVY_API_KEY`; `sources.strength` |
| Stream cache | normalised per-run streams and downloaded FIT files | `$SPORTS_CACHE_DIR` (see [data.md](data.md)) |

**Scripts can't call the MCPs**; only the agent can. So a refresh = the agent pulls → writes a snapshot JSON (format
in `schemas/`) → `build/refresh.py` does the rest. Plain HTTP APIs (Hevy, habit trackers) are pulled by scripts.

## COROS MCP

- `querySleepHrv`: max 7 days per call, and it returns the full nightly time series (~20k tokens a call). Keep only
  the daily *assessment* (average, normal range, baseline). Dates are **wake-up days**.
- `queryDailyHealthData(days=N)`: compact; sleep stages, stress, steps. Daily data starts when the account was
  connected to the MCP; nothing earlier exists.
- `queryRestingHeartRate(days=N)`: compact.
- `queryTrainingLoadAssessment`: returns only the **last 30 days** whatever `days` says. Pull at least monthly or the
  history is lost.
- `queryActivityFitFileDownloadUrls`: the date-range form errors ("Tool call anomalies detected"); use **one call per
  `labelId`** with its sport type. Limit: **50 FIT files per 24 h**. URLs are plain S3 links; download with
  `curl -f --retry 3`. Get labelIds from `querySportRecords`.
- `querySportRecords`: activities go back further than the health data; average HR is included. It is also the run
  list for athletes without Strava (`coros_mcp.md → activities`): the record's name shows as "Location", times come as
  `startTimestamp` / `endTimestamp`, and there's no elevation (taken from the FIT file).
- `getActivityDetail(labelId, sportType)`: compact (~150 tokens) and the only place with **training load, aerobic TE,
  anaerobic TE, training focus** (the FIT files don't carry TE in a usable form). Activities imported from elsewhere
  return 0.0 / 0.0.
- **Team sports** may be recorded in a no-GPS mode (Soccer mode turns GPS on): match them by name too
  (football / futsal / fútbol) and write them into the snapshot under the load sport's code (football = 1003).
  Fetch the FIT with the activity's real sport code. Only HR is used.
- The MCP can't change a sport type. A file from another brand imported with the wrong sport can be fixed with
  `build/fit_set_sport.py original.fit fixed.fit --sport soccer` (changes only the sport bytes and the CRC) and
  re-imported in COROS Training Hub: COROS matches the start time and replaces the activity in place.
- Workouts can be created and scheduled (`createScheduledWorkout`, `updateScheduledWorkout`); strength days can't, and
  moving or deleting scheduled workouts is done in the app.

## Strava MCP

- `list_activities`: max 100 per page; `include_tags=true` gives the `Race` / `Workout` tags the CSV lacks. No average
  HR in the summary (metrics.py takes it from the stream).
- Runs get renamed on Strava days later: pull the last 30 days at every refresh, not just since the last snapshot,
  and re-send runs whose name or shoe changed (later snapshots win by id). Names verbatim, emoji included.
- `get_activity_streams`: works, but the output lands in the agent's context; prefer the watch's FIT downloads for
  bulk. Small pulls (`streams=[distance, altitude]`, resolution 100–400) are how runs recorded without altitude get
  Strava's own elevation (`$SPORTS_CACHE_DIR/alt_strava/`).
- A shoe with no km yet has no `total_distance` in `get_gear`: store 0.

## Hevy API

Plain HTTP, so scripts can call it: read workouts, routines and templates; **create or update** routines
(`POST` / `PUT /v1/routines`) and custom exercises (`POST /v1/exercise_templates`). **There is no DELETE**: anything
created must be removed in the app, so check for an existing one first, and **never create or change a routine or
exercise without the athlete's yes**. Routine `notes` are write-only (`GET` doesn't return them), so a `PUT` built from
a `GET` blanks them: resend the full notes. `rest_seconds` doesn't come back either. Exercise templates can't be
edited. Free accounts are limited in custom exercises; if the API refuses, retry later. The API has no image field:
pictures for custom exercises are uploaded in the app. The spec is embedded in
`https://api.hevyapp.com/docs/swagger-ui-init.js`.

## intervals.icu API

- **Runs, files, shoes** (spec: `https://intervals.icu/api/v1/docs`, OpenAPI JSON): `GET /athlete/0/activities?oldest&newest`
  (types `Run`, `TrailRun`, `VirtualRun`; `id` like `i123`; `start_date_local` without offset; distance in m;
  `average_heartrate`, `max_heartrate`, `total_elevation_gain`, `gear {id, name, distance}`, `race`, `source`),
  `GET /activity/{id}/file` (the original file, **gzipped**: FIT, GPX or TCX), `GET /athlete/0/gear` (`type: "Shoes"`,
  `distance` m, `purchased`, `retired` as a date). Activities with `source: "STRAVA"` have no file and are left out: the
  watch must be connected to intervals.icu directly.
- **Cloudflare** in front of the API may refuse Python's default user agent: the connector sends its own.
- **Limits:** 10 calls a second, 2500 per 15 minutes, 5000 a day; a 429 carries `Retry-After`.
- The connector's first runs pull starts at the history's last run (120 days back with no history); later ones at the
  last pull minus 30 days, so renames and shoe changes come back.
- `build/sources/intervals.py`, run by `build/refresh.py` when `config.json → sources.wellness` is `"intervals"` and
  `INTERVALS_API_KEY` is set (intervals.icu → Settings → Developer Settings). No agent needed.
- `GET https://intervals.icu/api/v1/athlete/0/wellness?oldest=…&newest=…`, HTTP basic auth with the user name
  `API_KEY` and the key as password; athlete `0` = the key's owner. Each record's `id` is its date.
- Pulls from the last `wellness` snapshot's last day minus 3 (late syncs), or 180 days back the first time
  (`--days N` for more). `--from-file` converts a saved answer (tests).
- Fields used: `hrv` (RMSSD; `hrvSDNN` only when there's no RMSSD), `restingHR`, `sleepSecs`, `sleepScore`,
  `avgSleepingHR`, `steps`, `stress`, `atl` / `ctl`. No sleep stages: the Recovery page then shows hours per night.
- The endpoint and fields follow intervals.icu's forum documentation; the converter is tested against a sample answer,
  not yet a live account. A 401 / 403 means the key is wrong.

## Other files

- Some FIT parsers mis-read COROS files (distance rebuilt as 0 when the file has no distance field): that's why
  `build/fit_lite.py` exists, cross-checked on export files.
- Habit trackers and other apps: write a day-log snapshot (`<sport>_<date>.json` with `days`) from a script listed in
  `config.json → refresh`, and add the sport to `sports.day_logs`.
