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
| **Strava archive** | archive | every activity: name, type, date, distance, time, elevation, heart rate, shoe, and its FIT / GPX / TCX file | all running pages | a Strava account (the export is free) | supported |
| **Strava MCP** | MCP | new runs since the archive, renames, tags, shoes (`get_gear`), other sports' names, gym sets (`get_strength_workout_details`) | keeps the pages current | a Strava subscription | supported |
| **COROS MCP** | MCP | the run list, HRV, resting HR, sleep, training load, training effect per activity, original FIT files (laps, gym sets), workouts pushed to the watch | new runs without Strava, Recovery page, Load comparison, Strength heart rate, workouts on the watch | a COROS watch | supported (the run list: new) |
| **Hevy API** | API | gym sessions set by set | Strength page | Hevy Pro (API key) | supported |
| **Day logs** | script | days with a sport logged in an app (e.g. a habit tracker) | calendar, Strength → other sports | a script of yours in `config.json → refresh` writing `data/snapshots/<sport>_*.json` | supported |
| **Activity-file folder** | files | runs from any FIT / GPX / TCX files: a Garmin, COROS or Suunto bulk export, single exports, a watch's USB folder | all running pages, without Strava | nothing | supported |
| **A folder that fills itself** (`folder`) | files | new runs from files a phone app or Syncthing drops into folders you name (`config.json → activity_folders`) | new runs, for watches with no API (Xiaomi, Huawei…) | the app that exports (HealthFit on iPhone, Health Sync or Gadgetbridge on Android) | supported (new, tested on sample files) |
| **intervals.icu** | API | new runs with their original files, shoes, and wellness (HRV, resting HR, sleep, load) from many devices; later planned workouts sent to Garmin and COROS watches | new runs and Recovery for any watch it connects to; later workouts on the watch | a free intervals.icu account, the watch connected to it directly, and its personal API key | runs, shoes, wellness: supported (new, tested on sample answers); workouts: planned |
| **Garmin personal API** (`garmin`) | API | new runs with their original files; HRV with Garmin's normal range, sleep (stages, score), resting HR, stress | new runs and Recovery for Garmin watches | a Garmin Connect personal API key (free; up to a year, then a new one) | supported (new, tested on sample answers) |
| **Polar AccessLink** (`polar`) | API | new runs from the last 30 days with their files; nightly HRV and sleep | new runs and Recovery for Polar watches | a free API client and one authorisation in the browser | supported (new, tested on sample answers) |
| **Garmin, unofficial** (`garmin_unofficial`) | library | new runs, files and **shoes**, signing in with your Garmin password through the phone app's sign-in | shoes for Garmin athletes | `pip install garminconnect` and signing in once | opt-in, **unofficial** (Garmin may break it at any time; tested on sample answers) |

See [Why not Strava's API](#why-not-stravas-api) for what Strava allows since June 2026.

Garmin directly: Garmin Connect has offered a personal API key for individuals since October 2026 (the `garmin`
connector). It has no shoes; the unofficial `garmin_unofficial` connector adds them, at the cost of signing in with your
password through endpoints Garmin doesn't offer for this.

## Why not Strava's API

Since 1 June 2026 ([API Policy](https://www.strava.com/legal/api_policy)):

- **The API needs a Strava subscription** (section 3.3), personal apps that read only your own data included: existing
  ones stopped working on 30 June 2026.
- **Strava API data may not go into any AI tool**, "ingestion into a context window" included (5.3), **except through
  Strava's own MCP** (3.5), itself for subscribers only. An agent reading your runs is such a tool.
- **No scraping** (5.5), and no other MCP or middleman passing Strava data on (5.16). So the community Strava libraries
  and MCP servers don't help: they need the paid API, and the policy forbids the use.
- **The bulk export stays free** for every athlete, and the policy says nothing in it limits that (6.6).
- Services that import from Strava (intervals.icu among them) may not pass Strava-sourced activities on through their
  own API.

What pacecraft does: the archive for the history, Strava's MCP for subscribers, and for everyone else new runs from
the watch's side, where the data is made: COROS's MCP, Garmin's personal API, Polar AccessLink, intervals.icu
connected to the watch, or a folder a phone app fills ([connectors.md](connectors.md) → Routes). It ships no Strava
scraper.

## By watch

What works today, and what the planned parts add (the steps for each: `python3 build/routes.py <watch> --phone
<ios|android>`, [connectors.md](connectors.md) → Routes). History: the Strava archive, or the watch's own export. New runs
without a Strava subscription: the column "New runs" (intervals.icu and the folder are tested on sample data, not yet on
a live account).

| Watch | History | New runs | Recovery page | Workouts on the watch | Planned |
|---|---|---|---|---|---|
| **COROS** | Strava archive, or its own export | Strava MCP, or COROS MCP | ✓ COROS MCP | ✓ COROS MCP | |
| **Garmin** | Strava archive, or Garmin's data export | Garmin's personal API, intervals.icu, or Strava MCP (shoes: Strava MCP or the unofficial connector) | ✓ Garmin's personal API, or intervals.icu | – | workouts via intervals.icu |
| **Polar** | Strava archive, or Polar Flow's exports | Polar AccessLink (last 30 days: refresh monthly), intervals.icu, or Strava MCP | ✓ Polar AccessLink (HRV, sleep), or intervals.icu | – | |
| **Suunto** | Strava archive, or the Suunto app's export | Strava MCP, or intervals.icu | ✓ via intervals.icu | – | |
| **Apple Watch** | Strava archive | Strava MCP, or HealthFit / BreakAway → intervals.icu, or HealthFit → a folder | ✓ via intervals.icu through a sync app | – | |
| **Xiaomi, Huawei…** (bands) | Strava archive | Strava MCP, or the phone's health app → HealthFit / Health Sync → intervals.icu or a folder | where the band's data reaches intervals.icu | – | setup guides |
| **Others** (Wahoo, …) | Strava archive | Strava MCP, or intervals.icu where it connects | ✓ where intervals.icu supports the brand | – | |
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
- **Other sports** in the folder are left out for now (the gym's watch heart rate on Strength and the sport tabs on
  History need Strava or COROS); GPX files that don't say their sport are left out unless imported with `--assume-run`.
- **New runs:** drop new files into the folder, or let a connector bring them: intervals.icu, COROS's MCP, or a folder
  that fills itself (`folder`, [connectors.md](connectors.md)).

## intervals.icu

intervals.icu collects activities and wellness from Garmin, Polar, Suunto, COROS, Huawei, Oura, WHOOP and others
through official connections, and from Apple Health through third-party apps. It has an official API with a personal
key (intervals.icu → Settings → Developer Settings; HTTP basic auth with the user name `API_KEY`). The `intervals`
connector ([connectors.md](connectors.md)); the API's details in [sources.md](sources.md):

- **Wellness → the Recovery page (supported).** `config.json → sources.wellness: "intervals"` and
  `INTERVALS_API_KEY`; `build/refresh.py` runs `build/sources/intervals.py`, which writes `wellness_intervals_<date>.json` snapshots in
  the same daily records COROS uses. intervals.icu gives no HRV normal range, so the build computes one from the
  athlete's own nights ([metrics.md](metrics.md) → Recovery). Sleep comes without stages.
- **Runs, their files and shoes (supported, new).** `sources.activities`, `fit_files` and `gear: "intervals"`: new runs
  with their names, the original file of each, and the shoes. **Connect the watch to intervals.icu itself**: runs that
  reach intervals.icu through Strava can't be passed on (Strava's terms), so they're left out with a message.
- **Planned workouts → the watch (planned).** intervals.icu sends the next week of planned workouts to Garmin Connect and COROS,
  which sync them to the watch; the run review would write them to intervals.icu instead of COROS.

A plain API with a key means `build/refresh.py` can pull it without an agent, like Hevy.

## Adding a source

A source is a connector: [connectors.md](connectors.md) → Writing one. Data the engine doesn't read at all yet (a
pain score, a habit) can start as a `config.json → refresh` script plus a plugin ([plugins.md](plugins.md)).

## Sources for the facts above

- intervals.icu: [integrations](https://www.intervals.icu/integrations/), [wellness](https://www.intervals.icu/features/wellness/),
  [open API](https://www.intervals.icu/features/open-api/), [planned workouts to Garmin](https://forum.intervals.icu/t/upload-planned-workouts-to-garmin-connect/1521?page=7)
- Garmin export layout: [Garmin forum](https://forums.garmin.com/apps-software/mobile-apps-web/f/garmin-connect-web/366712/how-do-i-export-fit-file-in-batch)
- COROS: [Requesting a bulk export of COROS data](https://support.coros.com/hc/en-us/articles/25002333092500-Requesting-a-Bulk-Export-of-COROS-Data)
- Polar: [Exporting training sessions from Polar Flow](https://support.polar.com/us-en/export-training-sessions-flow),
  [AccessLink API](https://www.polar.com/accesslink-api/) (OpenAPI: `swagger.yaml` there)
- Garmin personal API: [FAQ](https://developer.garmin.com/gc-developer-program/personal/personal-faq/),
  [Swagger docs](https://developer.garmin.com/gc-developer-program/personal/swagger-docs/)
- Unofficial Garmin library: [python-garminconnect](https://github.com/cyberjunky/python-garminconnect)
- Suunto: [file types the Suunto app exports](https://www.suunto.com/en-dk/Support/faq-articles/suunto-app/what-type-of-files-can-i-export-from-the-suunto-app/),
  [forum: data export](https://forum.suunto.com/topic/5003/data-export)
