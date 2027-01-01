# Data files

Everything lives in the project folder's `data/`. Files an agent or the athlete writes have a JSON Schema in
[`schemas/`](../schemas/) and are checked by `build/validate.py` (run first by `build/refresh.py`). Generated files are
never edited by hand.

## Written by the athlete or the review skills

| File | What |
|---|---|
| `plan.json` | the training plan, source of truth for plan.html: `weeks` → `days` (`mon`…`sun`) → sessions `{t: easy/long/quality/race/rest/legs or a team sport's name (config.json → sports.load), txt, km}`, optionally `name` (as on Strava and the watch: `CV 3x2km`), `summary`, `steps` [lines of the workout], `time` (`HH:MM`) and `minutes` for the calendar (docs/calendar.md); per week `start`, `phase`, `km`, `long_km`, `legs` (heavy/light/none = leg session A, on `legs_day` or Tuesday), `legs_b` (day of the short session B, or null), `gym` (this week's changes to the strength plan's schedule: {weekday: routine key, or null to drop that day}), `open` (team sports the week can take on their `days`), `deload`, `tag` (race/decision), `label` (peak/taper/recovery, a pill; in `taper` and `recovery` weeks the load mix gets no verdict), `note` (a string, or labelled points `[{k, v}]`) + `note_review` (see AGENTS.md → Week notes). Also `load_targets` {phase: {low, high, anaerobic: [min, max] %}}, `phases` {key: {name, desc, like?}} (any key; `like` = base / 10k / half / marathon, the standard phase whose load targets, leg prescription and score rules it takes unless the plan sets its own), `leg_rx` {phase: {sets, reps, rir}}, `leg_routines` (legs A/B, routine shape as below), `swaps` {sport: {pill, week (each {base, other}: how a week takes it), note}}, `sport_dates` {sport: [fixed dates]} and `sport_notes` {sport: text} (kept by the run review); the plan page's text: `description`, `intro` (HTML), `idea` and `rules` (boxes `{kind, title, html}`), `paces` {note with `{vo2max}` `{threshold_pace}`, rows [effort, pace, HR, use]}, `templates` {intro, weeks [{key, title, desc, id?, days}]}; `aims.v150` {pace_s, warn_s, by} = the pace-at-150 aim (green ≤ pace_s, amber ≤ warn_s); `checkpoints` [{date, name}] = dated decisions shown with the race countdowns. No plan yet: the plan page says so and the load mix uses base-phase targets |
| `races.json` | `races`: past races (detected from names like `10K Name 43:26`, confirmed by the athlete): id, date, name, `label_km`, `official_time`, `kind` road/trail, `own_course` (a virtual race or group run on a course of your own: no streets on its map, no course data from the event), `use_in_model`, `effort` (trail: race/controlled/easy), note, confirmed. `goals`: date, race, target (e.g. "43:00–43:25 (B)"), `distance_km`, `gain_m`, `summary` (the Next races card), `course` ({`grade`: % the gradient adds to each km's pace, `climb`: [from km, to km]}, used for every edition; without it, worked out from the recording's altitude when that's good enough), `plan` (race-day plan: text, `**bold**` allowed), `splits` {head, rows, allowance?} (optional per-km table; `allowance` {"1": "crowd at the start"}: km whose plan has time for something outside the athlete, where running faster costs nothing in the race rating), `event` (optional, also on `races`: the race's usual name when this entry's differs, so its editions are found), `analysis` (optional link to an archived analysis page) |
| `reviews.json` | `entries`, one per run review, newest first: date, `mode` (weekly / block / race / marathon decision, joined with " + "), weeks, verdict, `volume` [{week, planned_km, actual_km, planned_runs, actual_runs}], `load_balance`, readiness, `wins` / `flags` [{t, d, more?}], `notes.other` (context and decisions), changes, watch pushes, `watch_next`, `follow_up` [{item, status done/partly/not/n/a, outcome}] = answers to the previous entry's `watch_next` |
| `settings_log.json` | written by the Settings dialog of server mode ([server.md](server.md)): `changes`, oldest first, one per changed key: `at` (ISO time), `key` (config.json path, e.g. `hr.lt1`), `from`, `to` (null = not set: the default), optional `why`. Read by the run review |
| `observations.json` | events between reviews (illness, pain, HRV dips, tests, races), newest first: date, `tag`, `t` (headline with the key number), optional `text`, `points` [{k: label, v: text or list}], `brief` for a race ({worked, cost, next}: one or two sentences each, on top of its page with the points folded below). `body_tags`: body-part tags that group with illness and pain. A tag starting with `illness` or `pain` gives that week full plan marks in the score; `?` suffix = unsure |
| `run_types.json` | `runs` {strava_id: {type, date, name, note}}: hand overrides of a run's type |
| `strength_plans.json` | every strength plan version, oldest first (the last is current; a change is a new full entry): date, summary, priorities, week, rules, changes, `routines` [[name, duration, [[exercise as in Hevy, sets × reps, note]]]] (a note holding a link is `{"html": …}`), optional `why`; optional `schedule` {weekday: routine key} (a routine's key is its name before ` · `, lower case, dashes: `Full body A` → `full-body-a`), which puts the routines on the plan's weeks as gym sessions from the entry's date (plan.html, the calendar, ✓ / ✗ like leg sessions), and `legs` {routine key: heavy / light / none} (heavy shows the phase's `leg_rx`, light in easier, taper and race weeks). `order`: routine keys in the order of the routine picker's buttons (plan.html → Gym) |
| `strength_reviews.json` | one entry per strength review, newest first |
| `insights.json` | optional commentary boxes `{entries: [{page, slot, kind, title, html}]}` shown at a page's slots |
| `scores.json` | optional daily scores (pain, soreness…) `{key: {label, what, scale, limit, rule, missing, source, days: [{date, score, note}]}}`, written by the agent when the athlete reports one (or by a script from an app); read by the run review and shown by a daily-score plugin (examples/plugins/daily_score.py). Schema: `schemas/scores.json` |
| `progressions/<name>.json` | optional skill ladders (steps, Hevy exercises, tests read from the logs) for a skill-progression plugin (examples/plugins/skill_progression.py). Schema: `schemas/progression.json` |
| `shoes.json` | colours per Strava shoe id: `colour` [light, dark], `stripes`, `ring` [light, dark] for a pair whose colour is the card's own |
| `breaks.json` | `from` (start of the breaks strip) + `notes` {a date inside a break: what happened} |
| `setup.json` | a new athlete's setup: what they asked for (`asked`, where setup ends), `history` (source, the day the archive was requested), `connections` {app: {status ok/todo/later/no, note}}, interview keys `answered` (docs/setup.md), where the zones come from (`zones`: placeholder / provisional / data / athlete), `later`, `done`. Written by sports-setup after each step, shown on guide.html (build/guide.py) |
| `fixes.json` | hand fixes for single activities: `watch_fold` (sets recorded per side), `rep_hrr_skip` {strava_id: why} |

## Snapshots (`data/snapshots/`)

Raw pulls, dated `<kind>_<YYYY-MM-DD>.json`, written by a connector ([connectors.md](connectors.md)): the agent from
MCP calls, or a script for plain APIs. Kinds are named after what they hold, so any connector writes the same kind;
the file names and the older names still read are in `build/snapshots.py`.
Never edited, only added; later snapshots override earlier ones (by id or date). Every one has `source`, `fetched`,
`notes`.

| Kind | What |
|---|---|
| `runs` (`runs_<connector>_<date>`; older: `runs_<date>`, `strava_runs`) | runs newer than the history, from any activities connector (the same run from two: [connectors.md](connectors.md)): id, name (verbatim, emoji included), start_local, distance (m), moving/elapsed time, elevation_gain, relative_effort, tags (`Race`, `Workout`: Strava only), `coros_label_id`, `gear_id`; optional `avg_hr`, `max_hr` |
| `gear` (`gear_<connector>_<date>`; older: `gear_<date>`, `strava_gear`) | shoes (id, name, description, retired, total_m, brand, model, optional `bought` / `retired_on` dates) + optional `runs` {run id: gear_id} for re-tagged runs |
| `strava_other` | names and Strava ids of non-run activities {id, name, sport_type, start_local}, put on the watch records starting within 3 min |
| `coros` | `days` [{date (wake-up day), hrv, hrv_lo, hrv_hi, hrv_base, rhr, steps, stress, sleep_min, deep/light/rem/awake_min, sleep_score, sleep_hr, load_short, load_long}] + `fitness` (vo2max, threshold_pace, predictions). Missing values are omitted, not 0 |
| `wellness` | the same `days` records from any other source, with `source` (e.g. `intervals.icu`, written by `build/sources/intervals.py` as `wellness_intervals_<date>.json`); `hrv_kind: sdnn` when the source has no RMSSD. No ranges needed: the build computes them |
| `coros_te` | per run and load sport: label_id, sport (football always 1003), start_ts, load, aerobic_te, anaerobic_te, focus |
| `coros_other` | strength and other-sport records: label_id, sport, start_ts, end_ts, avg_hr, sets, name |
| `strength` (`strength_<connector>_<date>`) | gym sessions set by set from any strength connector (Hevy's API, a Strong or Hevy CSV export): id, start, end or minutes, title, exercises [{name, muscle, secondary, equipment, type, sets [{kind, kg, reps, seconds, meters, rpe}]}]. Only what changed since the connector's previous snapshots; `{id, deleted: true}` for a session gone from the app. Merged by `strength_log.py` ([connectors.md](connectors.md) → Strength) |
| `<sport>` (day logs) | `days` [dates]: the full history of a sport in `config.json → sports.day_logs` |

Plugins may add their own snapshot kinds (no schema here).

## Generated

| File | By | What |
|---|---|---|
| `runs.json` | metrics.py | one row of metrics per run (see [metrics.md](metrics.md)), plus zones, reference paces, `hr_speed_slope`, shoes |
| `activities.json` | metrics.py | team sports (config.json → sports.load) with load, watch training effect, `played`, `hr10`, `play` |
| `strength.json` | metrics.py | every gym session, from `strength_log.py` (`app`, sets, leg sets, focus, parts, regions, exercises with pattern and sets [kg, reps, s, rpe], `hr`, `watch`) + `other_sports` (watch recordings and day-log days; `source` = strava / coros / the app's name) |
| `load.json` | build.py | 28-day load balance, phase targets, verdict (null with a `reason` in taper and recovery weeks (`week_kind`), and when nothing in the last 28 days has heart rate: then the shares are null too), last 8 weeks, `spikes` (runs of the last 28 days and planned runs of the next 8 weeks > 10% longer than the longest of the previous 30 days, docs/metrics.md → Spikes): read by the run review |
| `assets/runs/<run id>.js` | build.py | a run's page content and chart points for run.html; `race-<date>.js` per goal race |
| `assets/streets/<area>.js` | build.py | the streets behind a race's map, from the cache (streets.py) |
| `calendar_state.json` | calendar_sync.py (build.py) | per calendar event (UID): content hash, SEQUENCE, when it last changed ([calendar.md](calendar.md)); the push connectors add what they've sent |
| `activity-files/activities.csv`, `activity-files/.imported/` | import_files.py | without a Strava archive: the runs found in `activity-files/`, in the archive's columns, with a copy of each file and `index.json` (what was read) |
| `health.json` | build.py | the merged daily health data (`coros` + `wellness` snapshots, later ones winning per day; `source` when it isn't COROS); HRV baseline and range computed where the source gives none (`hrv_range: computed`) |
| `v150_weekly.json` | build.py | {Monday: sec/km}: pace at the reference HR at the end of each week, frozen once the data reaches the next Monday |
| `v150_pairs.json` | metrics.py | per run, every steady point shifted to the reference HR: only read by v150_compare.py |

## Cache (`$SPORTS_CACHE_DIR`, outside the project)

`streams/<strava_id>.json.gz` (normalised per-run streams, written by extract.py), `fit/<strava_id>.fit` (watch FIT
downloads), `fit_other/`, `streams_other/` (load sports), `fit_climb/`, `fit_strength/` (by watch label id),
`fit_laps/` (any FIT with the watch's laps, matched by start time), `alt_strava/<strava_id>.json` (Strava's own
altitude for runs recorded without one: `{source, d, alt}`, applied by `extract.py → apply_alt_patches()` by distance), `tracks/<run id>.json` (the route, {t, lat, lon} every 5 s, for run.html; never leaves the cache as coordinates), `streets/<race id>.json` (the streets around a race, from OpenStreetMap by streets.py, shared by the races inside the same area), `hevy/templates.json` (hevy.py: exercise templates already fetched; the older `hevy/workouts.json` is read until Hevy's first strength snapshot).
A full Strava re-export can replace `$STRAVA_EXPORT_DIR` at any time; `extract.py --force` rebuilds the cache.
