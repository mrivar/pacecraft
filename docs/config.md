# config.json

The athlete's settings, in the project folder. Read by `build/config.py` into constants; the engine holds no athlete
numbers. Schema: [`schemas/config.json`](../schemas/config.json). **Every value is metric** (km, seconds per km,
metres, kg) whatever `units` says: units only change how numbers are shown.

Only `timezone`, `hr` and `threshold_pace_s_per_km` are required. With nothing else the pages build from runs alone.

| Key | What | Default |
|---|---|---|
| `athlete_file` | the athlete's notes the agent reads first (context, constraints, decisions) | `ATHLETE.md` |
| `sex` | `male` or `female`: the TRIMP load weighting (Morton: 0.64 · e^1.92x or 0.86 · e^1.67x) | `male` |
| `units` | `metric` or `imperial`: how distances, paces, elevation and weights are shown (text, tables, chart ticks), trail measures included (effort-mi/h, ft/mi, climbing in ft/h). Data and this config stay metric | `metric` |
| `timezone` | IANA name, e.g. `Europe/Berlin`: local dates and times | required |
| `day_starts_h` | a gym or other-sports session started before this hour counts as the previous day (as sleep is dated by the wake-up day); runs keep Strava's date | 4 |
| `season_start_month` | running seasons run from this month to the one before it (`2025/26`); every per-year analysis can be grouped by season or calendar year | 9 |
| `recent_from` | where the "recent" views start (ISO date): pace at the reference HR, the long windows on Load, monthly mixes, trail efforts, breaks and long runs on History. Set it when older heart-rate or GPS data is too noisy to read (an old watch, a chest strap bought later) | the first run's month |
| `drift_from` | first day of the drift chart on Fitness (ISO date) | `recent_from` |
| `calendar_from` | first month of the overview calendar (ISO date) | two seasons back |
| `calendar_sync` | the plan in the athlete's calendar app ([calendar.md](calendar.md)): `name` (the calendar pacecraft makes), `color` (`#rrggbb`, set when it's made), `include` (runs, races, gym, team or other sports by name), `times` (`{group: {weekday: "HH:MM"}}`; all-day without), `url` (where the pages are served, for a link in each event). Which calendars it's pushed to: `sources.calendar_out` | `Pacecraft`, `#e8710a`, runs + races + gym, all-day |
| `sources` | which connector feeds each kind of data: `{"activities": "strava_mcp", "wellness": "intervals", "strength": "hevy", …}`, a name or a list ([connectors.md](connectors.md); `python3 build/connectors.py list`). A capability left out is off: without `strength` or `wellness`, the Strength or Recovery page isn't built nor in the header, and metrics.py skips it | none |
| `strength_files` | the folder gym-app CSV exports go in (Strong, Hevy without Pro), absolute or relative to the project folder; read by the `strong_csv` and `hevy_csv` connectors | `strength-files` |
| `activity_folders` | folders that fill themselves with new activity files (a phone app's export, Syncthing…), absolute or relative to the project folder; read by the `folder` connector (`sources.activities: "folder"`) | none |
| `modules` | the older form of `sources`, still read: `{"strength": "hevy", "recovery": "coros"}` (recovery `"coros"` or `"intervals"`) means Strava's MCP for runs and shoes, that source for health, Hevy for strength. Ignored when `sources` is there | none |
| `hr.rest`, `hr.max` | HR reserve for the TRIMP load | required |
| `hr.lt1`, `hr.lthr` | aerobic threshold (LT1: easy = at or below it) and lactate-threshold HR: they split the load buckets | required |
| `hr.ref` | the reference HR of "pace at N bpm", the aerobic-fitness trend (docs/metrics.md). Pick it once: changing it later re-computes every run, but frozen weekly values (`data/v150_weekly.json`) and a pace aim in `plan.json → aims.v150` stay at the old one | LT1 − 5, rounded down to a multiple of 5 |
| `hr.zones` | five zones as `[low, high]` bpm pairs | required |
| `hr.zones_compare` | optional second set kept for comparison: `{label, note, zones}` | none |
| `hr.note` | how the zones were estimated (HTML, under the Zone definitions table) | none |
| `threshold_pace_s_per_km` | threshold pace: the anaerobic pace rule | required |
| `easy_share` | share of a run's HR time at or below LT1 for it to count as easy | 0.80 |
| `ref_paces` | the paces of the "HR at fixed paces" chart, `"m:ss"` per km | 7:00 … 4:00 |
| `rep_trace_from` | quality runs and races from this date keep a `rep_trace` (for the weekly score) | everything |
| `run_names` | regular expressions (case-insensitive) for `race`, `long`, `easy`, `intervals`, `tempo` in run names; see [metrics.md](metrics.md) → Run type | English defaults |
| `shoes.limit_km`, `shoes.warn_km` | replace a running shoe around here; amber from `warn_km` | 700, 600 |
| `body_weight_kg` | bodyweight lifts (pull-ups) count this plus any added weight | none |
| `short_night_h` | a night under this many hours makes the morning's readiness at least amber | 6 |
| `sports.strava` | Strava export activity type → sport (`"Weight Training": "strength"`) | common types |
| `sports.coros` | COROS sport code (as a string key) → sport | none |
| `sports.by_name` | `[[sport, regex, sport]]`: a sport refined by the activity's name (a Workout named boxing → boxing) | none |
| `sports.custom_codes`, `sports.custom_by_name` | COROS custom modes say nothing about the sport: `[[regex, sport]]` on the mode's name decides | none |
| `sports.load` | `{COROS code: {name, play_hr, play_min_s, label, emoji, abbr, days}}`: **team sports that affect running** (football, basketball, handball…), counted in the load balance next to runs. With `play_hr` (and `play_min_s`, default 60), minutes played are read from HR and each match gets a chart (see [metrics.md](metrics.md)). `label` / `emoji` / `abbr` (the calendar's code) default for known sports; `days` (e.g. `["tue"]`) = the weekdays it can take instead of a run: a plan week that lists it in `open` shows an "or <sport>" pill there. A plan session `{"t": "<name>"}` is a planned match | none |
| `sports.day_logs` | `{source, sports}`: sports whose session days come from an app (snapshots `<sport>_<date>.json`), e.g. a habit tracker | none |
| `sports.calendar` | `{sport: abbreviation}`: other sports shown on the overview calendar | none |
| `data_sources` | the footer line naming where the data comes from | none |
| `links` | `[[href, title, description]]`: the athlete's own extra pages on the overview's Pages cards | none |
| `analyses` | `[{href, title, date, summary}]`: one-off analysis pages (usually frozen copies, e.g. in `archive/`), listed newest first in History → **Analyses** and as one tile on the overview's Pages cards | none |
| `refresh` | the athlete's extra scripts run by `build/refresh.py` before extract (paths relative to the project folder) | none |
| `plugins` | personal plugins (paths relative to the project folder); see [plugins.md](plugins.md), and its Examples to start from | none |
| `isolated` | `true` for a demo or test project: `STRAVA_EXPORT_DIR`, `SPORTS_CACHE_DIR` and `ACTIVITY_FILES_DIR` are ignored (only the project's own `strava-export/`, `.cache/`, `activity-files/`), and `build/refresh.py` makes no API pulls and runs no `refresh` scripts. Keeps a shell set up for the athlete's own project from feeding their data into another one | false |
| `server` | server mode (`build/serve.py`): `host`, `port`, the opt-in agent refresh `agent_command`, `agent_timeout_min`, `git_sync` (pull before a refresh, commit and push after), and `settings: false` to hide the Settings dialog; see [server.md](server.md) | none |

Environment: `STRAVA_EXPORT_DIR` (the unzipped Strava archive; default `strava-export/` in the project folder),
`SPORTS_CACHE_DIR` (stream and FIT cache; default `.cache/` in the project folder), `HEVY_API_KEY` (strength module), `PACECRAFT_TOKEN` (server mode: the password of `build/serve.py`, [server.md](server.md)), `INTERVALS_API_KEY` (recovery from intervals.icu), `ACTIVITY_FILES_DIR` (the activity-file folder; default `activity-files/`; used when there is no Strava archive), `SPORTS_ROOT` (run the engine on another project folder; without it, the engine's own folder, or its parent when the engine is a subfolder such as `engine/` with no config.json of its own),
`SPORTS_CONFIG` (another config file, e.g. for tests).

In server mode the **Settings dialog** changes the everyday keys of this file from the pages ([server.md](server.md) →
The Settings button; the list is `build/settings.py → FIELDS`). It writes the whole file back in one fixed layout and logs
each change in `data/settings_log.json`. Never hardcode paths: if one is missing, ask the user.
