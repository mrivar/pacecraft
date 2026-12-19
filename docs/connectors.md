# Connectors: where the data comes from

Every source of data is a **connector**: one Python file in `build/sources/` (the athlete's own in `sources/` in the
project folder). A connector declares the **capabilities** it provides and turns what its source gives into the
engine's own files: snapshots in `data/snapshots/` (formats in `schemas/`, kinds in `build/snapshots.py`), activity
files, or the cache. Everything after it (metrics, pages, plugins) reads those files and never knows which source
they came from.

Which sources exist and what works with each watch: [integrations.md](integrations.md). How each one behaves in
practice: [sources.md](sources.md).

## Capabilities

In the order a refresh pulls them:

| Capability | What | Written to |
|---|---|---|
| `history` | the whole past: every run with its file | read in place (`strava-export/` or `activity-files/`) |
| `activities` | new runs since the history: name, date, distance, time, heart rate, shoe, tags | `runs_<connector>_<date>.json` |
| `gear` | shoes and their distance | `gear_<connector>_<date>.json` |
| `fit_files` | each new run's original file | `$SPORTS_CACHE_DIR/fit/<run id>.<fit, gpx or tcx>` |
| `training_effect` | the watch's own load and training effect per activity | `coros_te_<date>.json` |
| `other_sports` | other sports' sessions and their names | `coros_other_…`, `strava_other_…` |
| `wellness` | daily health: HRV, resting HR, sleep, the watch's load | `coros_<date>.json`, `wellness_<connector>_<date>.json` |
| `strength` | gym sessions set by set | `strength_<connector>_<date>.json` |
| `workouts_out` | planned workouts sent to the watch (from the run review, not a refresh) | the watch |
| `calendar_out` | the plan's sessions and results sent to a calendar app, after the build ([calendar.md](calendar.md)) | a calendar of its own (Google Calendar: `google_calendar`) |

## Choosing them: `config.json → sources`

```json
"sources": {
  "activities": "strava_mcp",
  "gear": "strava_mcp",
  "fit_files": "coros_mcp",
  "other_sports": ["coros_mcp", "strava_mcp"],
  "wellness": "intervals",
  "strength": "hevy"
}
```

One connector name per capability, or a list (each is pulled, in order). A capability left out is off: its page
(Strength, Recovery) isn't built. `history` is never set: it's the Strava archive when `strava-export/` has one, else
the activity-file folder. `python3 build/connectors.py list` shows every connector; `check` checks this block.

The older `modules` (`{"recovery": "coros", "strength": "hevy"}`) is still read, as what it meant: Strava's MCP for
runs and shoes, COROS's MCP (or intervals.icu) for health, Hevy for strength.

## Kinds

| Kind | Who pulls | How |
|---|---|---|
| `script` | `build/refresh.py`, no agent | runs the file as a program with the capabilities to pull; needs its keys in the environment |
| `agent` | the agent, before `refresh.py` | an MCP server: `<name>.md` beside the file holds one `## <capability>` section of steps |
| `files` | the athlete, or an app | files in a folder: read by the build (the history), or by the connector's `main()`, which `refresh.py` runs like a script (`folder`) |

A refresh: `python3 build/connectors.py plan` lists the steps in order, the agent follows each `agent:` line
(`connectors.py show <name> <capability>`), then `refresh.py` runs the script connectors and builds.

## Snapshot names

A connector writes `<kind>_<connector>_<date>.json` (`runs_intervals_2026-12-10.json`; `build/snapshots.py → path_for`),
so two connectors never overwrite each other's file. Older names without the connector (`runs_<date>`,
`strava_runs_<date>`) are still read. Later snapshots override earlier ones by id (runs) or by date (health).

## The same run from two sources

The history and a connector, or two connectors, can bring the same run. `metrics.py → load_runs` treats runs starting
within 60 s of each other as one: **the first source to bring a run owns it** (the history first, then the snapshots
by date) and keeps its id and name. The other copy only fills what the owner lacks (heart rate, elevation, a shoe); its
id goes into the run's `alt_ids`, and its file stands in when the owner has none. Shoes: the newest gear snapshot of
each connector, together.

Run ids: Strava's (digits), intervals.icu's (`i…`), `coros-<labelId>`, `file-<UTC start>` (files). Pages link to
Strava and intervals.icu by the id (`pages/common.py → activity_url`). Hand fixes keyed by a run's id (`run_types.json`,
`fixes.json`, `races.json`) use the owner's id.

## The contract (version 1)

```python
# build/sources/intervals.py (or sources/my_source.py in the project folder)
REQUIRES = 1                       # this contract's version; another one → skipped, with a problem shown
LABEL = "intervals.icu"            # as the athlete knows it
KIND = "script"                    # script | agent | files
PROVIDES = {"wellness"}            # capabilities, from the table above
ENV = ["INTERVALS_API_KEY"]        # environment variables it needs
PACKAGES = []                      # packages beyond the standard library: only for unofficial connectors; missing =
                                   # skipped with the reason (connectors.py plan, refresh.py)
COST = "free"                      # what the athlete pays, in a few words
OFFICIAL = True                    # the source's own documented way in (False: a login scraper or similar)
TESTED = "live"                    # live: run on a real account · sample: only on saved sample answers
SETUP = """How to connect it, for the athlete, in plain words."""

def main(): ...                    # script: `python3 <file> [capability …]` pulls those (none = all)
if __name__ == "__main__":
    main()
```

The rules each connector keeps:

- **One source per connector.** It fetches and converts, nothing else: merging, metrics and texts are the engine's.
- **The same output for the same capability.** A runs snapshot from any connector follows `schemas/snapshot.runs.json`,
  with the connector's source in `source`; `validate.py` checks it before every build. A field only one source has
  (Strava's tags) is optional in the schema.
- **Only what it's asked.** A script connector gets the capabilities to pull as arguments and pulls only those.
- **Never breaks the build.** A failed pull is reported and the last data is used. A connector that doesn't load
  (wrong `REQUIRES`, an unknown capability, an agent connector without its `.md`) is left out and shown as a problem
  by `connectors.py` and `refresh.py`.
- **Snapshots are added, never edited.** Later ones override earlier ones by id or date.
- **Stdlib only**, like the rest of the engine. Keys come from the environment, never from a file that's committed.
- **Imports are free of side effects**: `connectors.py` imports every connector to read its declaration.

## Strength: gym apps

Every gym app's connector writes the same snapshot (`schemas/snapshot.strength.json`), and nothing after it knows
which app it was: `build/strength_log.py` merges them, `metrics.py` reads only that, and the pages name the app from
each session's `app`.

| Connector | App | How |
|---|---|---|
| `hevy` | Hevy | its API (Hevy Pro): every refresh, by itself |
| `hevy_csv` | Hevy without Pro | the app's CSV export, dropped in `strength-files/` |
| `strong_csv` | Strong | the app's CSV export (Strong has no API), dropped in `strength-files/` |
| `fitbod_csv` | Fitbod | the app's CSV export (`WorkoutExport.csv`); no session length or name in it |
| `jefit_csv` | JEFIT | jefit.com's data export (one file, `### … ###` sections; sets packed as `weight x reps`); no unit in it: the athlete's |
| `strava_mcp` | Strava (sessions logged there, or sent there by a gym app) | Strava's MCP (a Strava subscription): the agent saves `get_strength_workout_details`' answers, `sources/_strava_strength.py` makes the snapshot. Exercise, weight, reps, time and Strava's muscle groups; no warm-ups, drop sets, RPE or notes. Two Strava activities of one session are one (the fuller kept). The agent copies the answers, so the script checks them (`--counts`). Not complete: an activity it doesn't hold isn't taken as deleted. Limits (no timezone…): [sources.md](sources.md) → Strava MCP |
| `watch_strength` | the watch's strength mode | the strength FIT files in `$SPORTS_CACHE_DIR/fit_strength/` (COROS's MCP saves them): exercise *groups* (squat, bench press, pull-up), not exact movements. For athletes with no gym app; next to one, it only fills days the app has none |

The CSV connectors are read from what each format is documented to hold by the apps and tools that import it, not
from the app's own documentation (none documents its file): they say `tested: sample` until a real export is checked.
FitNotes isn't there yet: nothing describing its export could be found.

- **Only what changed.** A pull lists everything the source has and `strength_log.write_changes` writes the sessions
  that are new or changed since the connector's previous snapshots, plus `{id, deleted: true}` for one the app no
  longer has. A daily pull of a long history adds a few lines; a pull with no change writes nothing.
- **Only what the source says.** A connector leaves out muscles, equipment and type when its app doesn't give them;
  the engine fills them from the exercise name (`build/exercises.py`: `python3 exercises.py "<name>"` shows what it
  makes of one). Hevy's API gives its own, which win. Names are read in English: set the app to English before exporting.
- **kg and metres.** A CSV connector converts: the column's name says the unit (`weight_lbs`), else a unit column,
  else the athlete's units.
- **The same session from two apps** (a history imported from Strong into Hevy, or an export next to the API): sessions
  of two connectors starting within 10 minutes are one; the first to bring it owns it (by snapshot date; the same day,
  the connector named first in `sources.strength`), the other's id goes in `alt_ids`.
- **CSV exports:** `strength-files/` in the project folder (`config.json → strength_files`); each refresh reads the
  newest export of each app there, told apart by its header. An export holds the whole log, so it is complete:
  a session missing from it was deleted in the app.
- **Setup and the guide:** `build/sources/routes.json → apps` names each gym app (`gym: true`), its connectors, the
  guide for each and the paid plan one needs; `python3 build/routes.py --gym hevy --pro no` gives the connector and
  the steps, the setup skill asks for it (`data/setup.json → devices.gym`), and guide.html lists the apps from there.
  `routes.py --check` fails when a strength connector has no app.
- **Checking:** `python3 build/check_strength.py` writes the same sessions in every format (`build/strength_samples.py`),
  reads them back through each connector in a throwaway project and checks merging, re-pulls and deletions. The demo
  reads its gym log through `hevy_csv` at every build.
- **A new app:** a CSV export is a `Format` in a short file (copy `strong_csv.py`: its columns, date format and set
  types; `sources/_strength_csv.py` does the rest; a file that isn't one table gives its own `parse` and `detect`, as
  `jefit_csv.py` does); an API is a script connector that builds the sessions and calls
  `strength_log.write_changes` (copy `hevy.py`). Then an entry in `routes.json → apps` with its guides, a writer in
  `strength_samples.py` and its losses in `check_strength.py`.

## Routes: which connectors for which watch

A **route** is a way in for a watch and phone: which connector feeds each capability, the step-by-step guides the
athlete follows (their app's settings, a key, a sign-in), and what to check after. They live in
`build/sources/routes.json` (watches → routes in order of preference by phone; routes → sources, guides, check;
guides → steps with who does each, and `"level": "check"` when a fact comes from forums or an app listing rather than
the maker's documentation). `build/routes.py` reads it:

```bash
python3 build/routes.py xiaomi --phone ios --strava no   # the ways in, best first, with their steps
python3 build/routes.py --route apple_healthfit           # one route and its config.json → sources
python3 build/routes.py --check                           # every route's connectors exist and provide what it says
python3 build/connectors.py check-run [connector]         # after the first runs: is their heart rate detailed enough?
```

With a Strava subscription, Strava's MCP goes first for runs, names and shoes, and the route's copy of each run fills
in its file and heart rate. The setup skill (step 2) uses all this, records the choice in `data/setup.json → devices`,
and guide.html shows it as a checklist. Adding a watch or an app is an edit to `routes.json`, not code.

## Saved answers (the demo, tests)

An isolated project (`config.json → isolated`: the demo, test copies) never calls the network. Its
`config.json → saved_answers` (`{"intervals": "samples/intervals"}`) names a folder of saved API answers per connector,
and `refresh.py` runs those connectors with `--from-dir` on it. The demo uses it: its last two weeks of runs come in
through the `intervals` connector, from GPX files `demo/make_demo.py` writes, so every demo build runs a connector end
to end. A script connector supports `--from-dir` by reading its answers through `_common.Saved`.

## Signing in once

Some sources need the athlete once, at the keyboard: `python3 build/connectors.py pull polar --authorize` (Polar's
browser consent) and `python3 build/connectors.py pull garmin_unofficial --login` (Garmin's password). They ask
questions, so the athlete runs them in a terminal of their own; the agent never asks for or types a password. What they
print or save (a token) goes in the environment, never in a committed file.

## Writing one

1. Pick the capabilities and look at their schemas in `schemas/`.
2. Copy the closest connector (`intervals.py` for an API with a key, `polar.py` for OAuth, `strava_mcp.py` + `.md` for
   an MCP) into
   `sources/` in the project folder, and change the declaration and the pull. `sources/_common.py` has what they share:
   HTTP with retries (`Http`), saved answers for tests (`Saved`, `--from-dir`), activity files (`save_file` unzips and
   sniffs), run rows (`row`), the pull window (`runs_from`) and snapshots (`write`).
3. Add it to `config.json → sources`; `python3 build/connectors.py check`, then `connectors.py pull <name>` and
   `python3 build/validate.py`.
4. Something other athletes could use: propose it upstream ([customising.md](customising.md)).
