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
- `get_strength_workout_details(activity_ids)`: the sets of strength activities, one row per set (`exercise_name`,
  `muscle_groups`, and `weight` / `reps` / `duration` when recorded). Values are display text in the athlete's units
  (`"60.0 lb"`, `"55s"`), weights rounded to 0.1; `unit` is a category (Volume, Steps, Time), not a unit. Exercise names
  are Strava's library, not the app's: a Hevy session sent to Strava keeps most names but some change
  ("Single-Leg Hops" → "Plyo"). No warm-up flag, RPE or notes. Activities without sets come back with an empty list.
  A watch's strength recording sent to Strava carries its sets too (a COROS one: one lap per set and per rest).
- **What the strength connector can't fix** (`sources/_strava_strength.py`, `strength: strava_mcp`):
  - **No timezone.** Every call gives `start_local` only, so the session is read in config.json's timezone. A session
    abroad in another timezone is off by the difference: it can land on the wrong day, and it isn't matched with a gym
    app's copy of it (10 minutes apart at most), so with `["hevy", "strava_mcp"]` it shows twice.
  - **Strava's exercise names.** One lift can have two names when sessions come from Strava and from an app, or from
    Strava before and an app after, and its progression is then split in two.
  - **Muscles:** the first of Strava's `muscle_groups` is taken as the main one (an assumption: Strava doesn't say), and
    its groups are sometimes off (a Copenhagen plank: abdominals only).
  - **Weighted bodyweight exercises:** the weight comes without saying it is added to the body's (a weighted pull-up's
    6 kg), so the set reads as a 6 kg lift unless the name says "Weighted".
  - **A value it can't read** (a time or distance in a form not seen yet) is reported, and the set stays without it.
  - **Not complete:** a session deleted on Strava stays, and edits older than the 30 days re-pulled aren't seen.
  - **Sports searched:** WeightTraining, Workout and Crossfit; a session saved as another sport isn't looked at.
  - **The subscription:** without it nothing new comes in; what came in stays.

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

## Garmin personal API

- `build/sources/garmin.py`. Key: Garmin Connect (web) → Personal API → Create Key; shown once; expires after 30 days to
  a year (Garmin emails a week before). Each pull exchanges it for a 24-hour token:
  `POST https://personal.connectapi.garmin.com/personalapitoken-service/personal-api/personal-api-key/token` with
  `Authorization: ApiKey <key>`; then `Authorization: Bearer <token>`. No refresh tokens.
- Spec: embedded in the Swagger docs page (OpenAPI 3, 28 read-only paths). Used: activity search (`activityType=running`
  covers its subtypes; `startTimeLocal` is `yyyy-MM-dd HH:mm:ss`), `download-service/files/activity/{id}` (the original
  file **zipped**), HRV daily (`lastNightAvg`, `baseline.balancedLow / balancedUpper`), sleep summaries (**31 days a
  call**), daily summaries (`heartRate.restingValue`, `stress.avgLevel`; a year a call). Dates are wake-up days.
- No gear endpoint: no shoes. Untested on a live account (sample answers only).

## Polar AccessLink

- `build/sources/polar.py`. A client from admin.polaraccesslink.com (redirect `http://localhost`), then **once, by the
  athlete in a terminal**: `python3 build/connectors.py pull polar --authorize` (needs POLAR_CLIENT_ID / SECRET; the
  browser consent gives a code, exchanged at `https://polarremote.com/v2/oauth2/token`; the user is then registered with
  `POST /v3/users`, 409 = already). The access token doesn't expire: POLAR_ACCESS_TOKEN.
- **Only the last 30 days** of exercises (28 for Nightly Recharge and sleep), and only what reached Polar Flow after the
  authorisation: refresh at least monthly. `GET /v3/exercises` (non-transactional; `duration` is ISO 8601,
  `start_time` local with `start_time_utc_offset`), `/v3/exercises/{id}/fit`, `/v3/users/nightly-recharge`
  (`heart_rate_variability_avg`), `/v3/users/sleep` (stages in seconds, `sleep_score`). No names, no shoes, no resting HR.
- A 403 means the athlete hasn't accepted Polar's mandatory consents in Flow. Untested on a live account.

## Garmin, unofficial (python-garminconnect)

- `build/sources/garmin_unofficial.py`, opt-in. The only connector with a package outside the standard library
  (`PACKAGES = ["garminconnect"]`): without it, refresh skips it and says so. Signs in as the athlete through the phone
  app's sign-in (it broke in March 2026 when Garmin changed it; garth, the older library, was retired then).
- **Sign-in once, by the athlete in a terminal**: `python3 build/connectors.py pull garmin_unofficial --login` (email,
  password, two-factor code). The password isn't stored; tokens go to `~/.garminconnect` (or GARMINTOKENS).
- Used for: runs (`get_activities_by_date(…, "running")`), original files (`download_activity(…, ORIGINAL)`, a zip),
  shoes (`get_gear(profile_id)` + `get_gear_stats(uuid)`; `get_activity_gear(id)` per run). The gear fields aren't
  documented by the library: read defensively. Tested against a stand-in for the library, not a live account.

## Other files

- Some FIT parsers mis-read COROS files (distance rebuilt as 0 when the file has no distance field): that's why
  `build/fit_lite.py` exists, cross-checked on export files.
- Habit trackers and other apps: write a day-log snapshot (`<sport>_<date>.json` with `days`) from a script listed in
  `config.json → refresh`, and add the sport to `sports.day_logs`.
