# The plan in the athlete's calendar

The plan's sessions as events in the athlete's own calendar app (Google Calendar, Apple's iCloud Calendar, or any
other), kept in step with the plan and turned into results once done. `build/calendar_sync.py` makes the events;
every way into a calendar reads the same ones.

## Status

| Phase | What | Status |
|---|---|---|
| 1 | The events (`calendar_sync.py`), `assets/plan.ics`, the download link on plan.html, `name` / `summary` / `steps` / `time` / `minutes` on plan sessions | **built** |
| 2 | CalDAV push (iCloud, Fastmail, Nextcloud…): `build/sources/caldav.py` | planned |
| 3 | Google Calendar push (its API, OAuth): `build/sources/google_calendar.py` | **built**, tested on a mock of the API (not yet on a live account) |
| 4 | A subscription feed served by `serve.py` | planned |
| 5 | The `sports-calendar` skill (choose a route, sign in, first sync, check, remove), guide.py → ASK, AGENTS.md | planned |

## Decisions (agreed with the first athlete, 2026-12-19)

- **A calendar of its own.** Pacecraft makes one calendar (`calendar_sync.name`, default *Pacecraft*) and writes only
  there, so the athlete can show or hide every training event with one checkbox and give them one colour
  (`calendar_sync.color`, set when the calendar is made; the athlete's later choice in the app is never overwritten).
  It never touches another calendar or an event whose UID isn't its own. A calendar deleted in the app is made again at
  the next push, with every event.
- **All-day events, shown as free**, unless the athlete gives times: a session's own `time` (plan.json), or
  `calendar_sync.times` (`{"runs": {"tue": "07:00"}, "gym": {"thu": "19:30"}}`), or a goal race's `start` (races.json).
  A timed event's length is the session's `minutes`, else an estimate from its km.
- **Past days become results**: ✓ done (with the run's distance and pace), ✗ missed, ↷ done another day of the week
  (leg and gym sessions), and activities done without a plan as ✓ events of their own. The states are the overview
  calendar's (`pages/overview.py → day_items`).
- **Pushed on every refresh** (phases 2–3): only the events that changed. AGENTS.md's "ask before writing to the athlete's
  accounts" is agreed once, when the athlete connects the calendar (the skill), because pacecraft writes only to the
  calendar it owns.
- **What goes in:** `calendar_sync.include`, default `["runs", "races", "gym"]`; a team sport (`football`) or another sport
  (`climbing`, as named in `sports.calendar`) is added by name.
- **The plain pages can't keep a calendar in step**: opened as files they have no server to hold a sign-in. The page
  offers a one-off download; the sync is a script (`refresh.py`), so it needs no server either.

## The events

One per session and day, from the plan's first week to its end or the last goal race, whichever is later.

- **UID** `<date>-<slot>-<n>@pacecraft`: the slot is the session's group (`run` for easy / long / quality / race, `legs`,
  `gym`, a team sport's name; `x<type>` for activities done without a plan), `n` its order that day. A session whose
  text, km or result changes keeps its UID, so the calendar updates the event and nothing is duplicated; a session moved
  to another day is a new event there, and the old one goes.
- **`data/calendar_state.json`**: `{events: {uid: {hash, seq, modified}}}`. The hash covers what the calendar shows; a
  change raises SEQUENCE and LAST-MODIFIED (some clients ignore an update without it), and an unchanged event keeps
  both, so the file stays the same between builds when nothing changed. The push connectors keep their own record of
  what they've sent, to know what to delete.
- **Title**: an icon by type, then the name. 🏃 easy and long runs, ⚡ quality, 🏁 races, 🏋 leg and gym sessions, a
  team sport's emoji (`sports.load`), 🧗 🎾 🏊 🥊… for other sports. Then the name the athlete uses on Strava and the
  watch (skills/sports-run-review/references/coros-workouts.md): `Easy 35' + 4 strides`, `Long Easy 13km`,
  `CV 3x2km`, `Threshold 5×5'`, `HMP 2×15'`, `MP 3x3km`, a goal race's name. A session's own `name` wins; without
  it, it's read from `txt`. Results add `✓` / `✗` / `↷` before and the run's numbers after: `✓ ⚡ CV 3x2km · 10.9 km · 5:22/km`.
- **Description**: a summary line (`Quality Critical Velocity Run`; the session's own `summary` wins), the workout
  between rules, its targets from the paces table, then the week (phase, planned km, its note). Results start with
  what was done; races add the target, summary and race plan; every event links to its activity (Strava) and, with
  `calendar_sync.url`, to plan.html.

  ```
  Quality Critical Velocity Run
  ------
  15' warm-up
  3×2 km at 4:20
  3×2'30'' jog
  10' cool down
  ------
  Targets: HR 180–186
  ```

  The steps are the session's own `steps` when it has them (the run review writes the same steps it sends to the
  watch), else `txt` split on ` · `, with the first easy part as the warm-up and the last as the cool-down around reps.

## Ways in

| Route | Works with | Updates | Needs |
|---|---|---|---|
| **Download** (plan.html → *Download the plan for your calendar app*) | any | none: a one-off copy. Importing again skips or duplicates events, and sessions dropped from the plan stay | nothing |
| **CalDAV push** (phase 2) | iCloud (an app-specific password), Fastmail, Nextcloud… | at every refresh | the account's CalDAV address and a password in the environment |
| **Google push** (phase 3) | Google Calendar | at every refresh | a Google Cloud project with an OAuth client, signed in once |
| **Feed** (phase 4) | any app that subscribes to a URL | when the app re-reads it: Apple every 5–60 min, **Google only every 8–24 h**, not forceable | the pages served at an address the calendar's servers reach: Google fetches from its own servers, so a private network (Tailscale) isn't enough |

### Phase 2: CalDAV (`build/sources/caldav.py`)

A script connector with `PROVIDES = {"calendar_out"}`, run by `refresh.py` after the build when `config.json → sources →
calendar_out` names it (as `google_calendar` below). Stdlib `urllib`: find the calendar home (PROPFIND `current-user-principal` → `calendar-home-set`), make the
calendar once (MKCALENDAR with `displayname` and Apple's `calendar-color`), then for each changed event `PUT
<home>/<calendar>/<uid>.ics` (a PUT to the same name replaces the event: idempotent) and `DELETE` the ones gone. The
calendar's URL and what was sent (`{uid: hash}`) go in `data/calendar_state.json → caldav`. Keys:
`CALDAV_URL` (iCloud: `https://caldav.icloud.com`), `CALDAV_USER`, `CALDAV_PASSWORD` (iCloud: an app-specific password
from account.apple.com, never the account's own).

### Phase 3: Google Calendar (`build/sources/google_calendar.py`)

Turn it on with `"calendar_out": "google_calendar"` in `config.json → sources` (a list to push to several calendars);
`refresh.py` then runs it after every build (`push_calendars`, also after `--rebuild`; never in an isolated project).

**Setting it up, once** (the `sports-calendar` skill will walk through it):

1. [console.cloud.google.com](https://console.cloud.google.com): a new project → *APIs & Services* → enable the
   **Google Calendar API**.
2. *OAuth consent screen*: External, the app's name, the athlete's address as support contact and as a test user; then
   **Publish app** (In production). Unverified is fine for one's own account: Google shows a warning at the sign-in.
3. *Credentials* → *Create credentials* → *OAuth client ID* → **Desktop app**. Its id and secret go in the environment
   as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` (never in a committed file).
4. `cd build && python3 -m sources.google_calendar --setup`: signs in in the browser, makes the calendar and sends every
   event. `--status` shows the sign-in, the calendar and what's waiting; `--remove --yes` deletes the calendar.

How it works, through Calendar API v3. Sign-in: OAuth for installed apps (a loopback redirect on `127.0.0.1`, PKCE),
once (`--setup`). Scope `calendar.app.created` only: calendars the app made, their events and their colour, nothing else in the account.
The refresh token is saved in `~/.config/pacecraft/google_calendar.json` (mode 600, outside the project);
`GOOGLE_CALENDAR_TOKEN` in the environment wins (a server's env file). The calendar's id, what was sent (`{uid: hash}`)
and the last push are in `data/calendar_state.json → google_calendar`. An event edited by hand in Google is overwritten
the next time its session changes. `calendars.insert` makes the
calendar; `calendarList.patch` (`colorRgbFormat=true`) sets its colour once. Events get ids the app chooses (base32hex
from the UID: Google allows 5–1024 characters a–v, 0–9), so a push is `events.insert` and, on 409, `events.update`; never
a search. Deletions: `events.delete` for UIDs that left the plan. **Trap:** an OAuth app left in *Testing* gets its
refresh tokens expired after 7 days; the skill has the athlete set it *In production* (unverified is fine for one's
own account).

### Phase 4: the feed

`serve.py` serves `assets/plan.ics` at `/calendar/<secret>.ics`, `<secret>` a long random token in the env file, without
the basic-auth password (calendar apps can't send one). Health data: the secret is the only lock, and changing it cuts off
every subscription.

## Rules for the pushes

- Only the calendar pacecraft made, only UIDs ending in `@pacecraft`.
- Future events are deleted when they leave the plan; past ones are results and stay.
- A failed push is reported and never stops the build; the next refresh sends what's still different.
- Nothing personal in the engine: settings in `config.json → calendar_sync`, keys in the environment, state in `data/`.
