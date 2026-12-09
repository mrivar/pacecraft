# Integrations

Where the data comes from, what each connection gives, and what works with each watch. How each source behaves in
practice (rate limits, quirks, fixes) is in [sources.md](sources.md); the snapshot formats are in [data.md](data.md).

## How data gets in

Every source ends up as files in the project folder, and the build reads only those files:

- **Archives** (a bulk export of your history) are read in place: `strava-export/`.
- **MCP servers** (Strava, COROS) are called by the agent, which writes what they return as snapshot JSON in
  `data/snapshots/` (formats in `schemas/`, checked before every build).
- **Plain APIs** (Hevy, and any script listed in `config.json → refresh`) are pulled by `build/refresh.py` itself,
  no agent needed.

So adding a source means writing one more snapshot kind or one more script; the pages don't change.

## What's supported

| Source | Kind | Gives | Feeds | Needs | Status |
|---|---|---|---|---|---|
| **Strava archive** | archive | every activity: name, type, date, distance, time, elevation, heart rate, shoe, and its FIT / GPX / TCX file | all running pages | a Strava account (the export is free) | supported, required today |
| **Strava MCP** | MCP | new runs since the archive, renames, tags, shoes (`get_gear`), other sports' names | keeps the pages current | a Strava subscription | supported |
| **COROS MCP** | MCP | HRV, resting HR, sleep, training load, training effect per activity, original FIT files (laps, gym sets), workouts pushed to the watch | Recovery page, Load comparison, Strength heart rate, workouts on the watch | a COROS watch | supported |
| **Hevy API** | API | gym sessions set by set | Strength page | Hevy Pro (API key) | supported |
| **Day logs** | script | days with a sport logged in an app (e.g. a habit tracker) | calendar, Strength → other sports | a script of yours in `config.json → refresh` writing `data/snapshots/<sport>_*.json` | supported |
| **Activity-file folder** | files | runs from any FIT / GPX / TCX files: a Garmin, COROS or Suunto bulk export, single exports, a watch's USB folder | all running pages, without Strava | nothing | supported (new) |
| **intervals.icu** | API | wellness (HRV, resting HR, sleep, load) from many devices; later activities and planned workouts sent to Garmin and COROS watches | Recovery page for non-COROS watches; later workouts on the watch | a free intervals.icu account and its personal API key | wellness: supported (new, tested on sample data); activities and workouts: planned |

Garmin directly: no. Garmin offers no API or MCP for individuals, only for registered businesses, and the community
tools log in with your password through unofficial endpoints that break. intervals.icu has an official Garmin
connection, so it's the way in for Garmin data.

## By watch

What works today, and what the planned parts add. New: Recovery via intervals.icu (tested on sample data, not yet on a live account) and a watch's own export instead of Strava.

| Watch | Runs and every running page | Recovery page | Workouts on the watch | Planned |
|---|---|---|---|---|
| **COROS** | ✓ via Strava, or its own export | ✓ COROS MCP | ✓ COROS MCP | |
| **Garmin** | ✓ via Strava, or Garmin's data export | ✓ via intervals.icu | – | workouts via intervals.icu |
| **Polar** | ✓ via Strava | ✓ via intervals.icu | – | |
| **Suunto** | ✓ via Strava, or the Suunto app's export | ✓ via intervals.icu | – | |
| **Apple Watch** | ✓ via Strava (Strava app, or a sync app such as HealthFit) | ✓ via intervals.icu through a sync app | – | |
| **Others** (Huawei, Wahoo, …) | ✓ if it syncs to Strava | ✓ where intervals.icu supports the brand | – | |
| **Oura, WHOOP** (no runs) | – | ✓ via intervals.icu, alongside any watch | – | |

Heart-rate variability from different devices isn't comparable (most report RMSSD, Apple reports SDNN), which is why
the Recovery page judges every reading against the athlete's own baseline, never against fixed numbers.

## Strava archive

Strava → Settings → My Account → *Download or Delete Your Account* → *Request your archive*; it arrives by email,
sometimes after a few hours. Unzip it into `strava-export/` (or set `STRAVA_EXPORT_DIR`); `activities.zip` can stay
zipped. The engine reads:

- `activities.csv`: `Activity ID`, `Activity Date`, `Activity Name`, `Activity Type`, `Elapsed Time`, `Moving Time`,
  `Distance`, `Elevation Gain`, `Average Heart Rate`, `Max Heart Rate`, `Relative Effort`,
  `Average Grade Adjusted Pace`, `Activity Gear`, `Filename`;
- each run's file (`activities/<id>.fit.gz`, `.gpx`, `.tcx`): the second-by-second heart rate, speed and altitude
  every analysis is built on.

The Strava ids become the runs' ids (pages link to each run on Strava), the names drive the run types (an
"intervals" or "long run" in the name, with heart-rate rules on top: [metrics.md](metrics.md)), and the gear column
the shoes.

## Without Strava: an activity-file folder

Any folder of FIT, GPX or TCX files works in place of the Strava archive. Put the files (gzipped or not, loose or in
zips, zips in zips included: Garmin's export as it comes) anywhere under `activity-files/` in the project folder (or
`ACTIVITY_FILES_DIR`). When there's no Strava archive in `strava-export/`, `build/refresh.py` first runs
`build/import_files.py`, which keeps the runs, drops the same run found twice (FIT first), and writes the archive's
table (`activity-files/activities.csv`) plus a copy of each run's file; everything after reads them exactly as it
reads Strava's. Later refreshes only read new files. Where such folders come from:

| Source | How | Notes |
|---|---|---|
| Garmin | Garmin Connect → Account → *Export Your Data* (all of it, by email) | the activity files are zipped inside `DI_CONNECT/DI-Connect-Uploaded-Files` (or `…-Fitness-Uploaded-Files`), in the format they were uploaded in |
| COROS | Training Hub (desktop) → Activity List → *Export Data* | the whole history, by email |
| Suunto | Suunto app → export all data | users report exports with missing workouts: compare the count with the app |
| Polar | Polar Flow → Diary → a session → Export (FIT, TCX, GPX) | one session at a time |
| Any watch | single activity exports, or the watch's own folder over USB | |

What's lost without Strava, and how it's made up:

- **Names:** FIT files carry the sport, not your title. Run types then come from heart rate and structure alone
  (steady vs intervals vs long), and races are marked in `races.json` by hand or by the agent.
- **Shoes:** none in the files, so the History page has no shoe section.
- **Ids and links:** `file-<UTC start>` becomes the run's id; the calendar has no Strava link for it.
- **The numbers are the watch's own.** Strava recomputes distance from GPS, trims pauses and corrects elevation with
  its own elevation map. Checked on one runner's files: recent watch FIT files land within 0.1% of Strava's distance
  and elapsed time and on the same elevation; old phone or early-GPS files (2017–2019) differed by up to a third on
  short runs, and Strava's own TCX exports carry no altitude.
- **Other sports** in the folder are left out for now (the Strength page's watch heart rate and the other-sports
  table need Strava or COROS); GPX files that don't say their sport are left out unless imported with `--assume-run`.
- **New runs:** drop new files into the folder (or let intervals.icu supply them, below) instead of the Strava MCP.

## intervals.icu

intervals.icu collects activities and wellness from Garmin, Polar, Suunto, COROS, Huawei, Oura, WHOOP and others
through official connections, and from Apple Health through third-party apps. It has an official API with a personal
key (intervals.icu → Settings → Developer Settings; HTTP basic auth with the user name `API_KEY`). The plan:

- **Wellness → the Recovery page (supported).** `config.json → modules.recovery: "intervals"` and
  `INTERVALS_API_KEY`; `build/refresh.py` runs `build/intervals.py`, which writes `wellness_<date>.json` snapshots in
  the same daily records COROS uses. intervals.icu gives no HRV normal range, so the build computes one from the
  athlete's own nights ([metrics.md](metrics.md) → Recovery). Sleep comes without stages.
- **Activities → the activity-file folder (planned: fetching them; the folder itself works).** Original FIT files can be downloaded per activity, so new runs arrive
  without Strava.
- **Planned workouts → the watch (planned).** intervals.icu sends the next week of planned workouts to Garmin Connect and COROS,
  which sync them to the watch; the run review would write them to intervals.icu instead of COROS.

A plain API with a key means `build/refresh.py` can pull it without an agent, like Hevy.

## Adding a source

1. Decide what it feeds: an existing snapshot kind (look at `schemas/`) or a new one.
2. Write a script that pulls it and writes `data/snapshots/<kind>_<date>.json`, valid against its schema. Plain API:
   list the script in `config.json → refresh` so `build/refresh.py` runs it. MCP only: add a step to
   `skills/sports-refresh/SKILL.md`.
3. Something the engine doesn't read yet: start as a plugin ([plugins.md](plugins.md)); if other athletes would want
   it, propose it upstream ([customising.md](customising.md)).

## Sources for the facts above

- intervals.icu: [integrations](https://www.intervals.icu/integrations/), [wellness](https://www.intervals.icu/features/wellness/),
  [open API](https://www.intervals.icu/features/open-api/), [planned workouts to Garmin](https://forum.intervals.icu/t/upload-planned-workouts-to-garmin-connect/1521?page=7)
- Garmin export layout: [Garmin forum](https://forums.garmin.com/apps-software/mobile-apps-web/f/garmin-connect-web/366712/how-do-i-export-fit-file-in-batch)
- COROS: [Requesting a bulk export of COROS data](https://support.coros.com/hc/en-us/articles/25002333092500-Requesting-a-Bulk-Export-of-COROS-Data)
- Polar: [Exporting training sessions from Polar Flow](https://support.polar.com/us-en/export-training-sessions-flow)
- Suunto: [file types the Suunto app exports](https://www.suunto.com/en-dk/Support/faq-articles/suunto-app/what-type-of-files-can-i-export-from-the-suunto-app/),
  [forum: data export](https://forum.suunto.com/topic/5003/data-export)
