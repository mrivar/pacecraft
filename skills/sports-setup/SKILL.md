---
name: sports-setup
description: Set up pacecraft for a new athlete - check the tools, ask about the athlete, estimate heart-rate zones and threshold pace from their data, write config.json and ATHLETE.md, pull recent runs and build the pages for the first time. Use when the user asks to set up, install or start pacecraft, or when there is no config.json in the project folder.
---

Set up the project folder (this repo, or `SPORTS_ROOT`). Read `AGENTS.md` and `docs/config.md` first. Go step by
step and tell the user what each step is for; ask before anything that writes to their accounts.

## 1. Check the tools

- `python3 --version` ≥ 3.12.
- `STRAVA_EXPORT_DIR` points at an unzipped Strava archive with `activities.csv` (and `activities.zip` or an
  `activities/` folder); `SPORTS_CACHE_DIR` at a folder outside the repo (create it if the user agrees). Missing:
  explain where to get them (SETUP.md) and how to set them for this agent; never guess paths.
- MCP servers: try a cheap call on each (`strava.get_athlete_profile`; `coros.queryUserInfo` if the user has a COROS
  watch). Not connected: point to SETUP.md → Connect the MCP servers and wait.
- Hevy: only if the user logs their gym sessions there; `HEVY_API_KEY` set.

## 2. Ask about the athlete

One short round of questions, not an interrogation; offer sensible defaults:
- goal races (date, distance, target), or "just get fitter";
- running days a week, the long-run day, days that are never possible;
- other sports and the gym (which days, how hard), a team sport that should count as load;
- injuries and current niggles; anything a coach must know;
- watch and units (metric / imperial), timezone, when their running season starts.

## 3. Settings from the data

Run `python3 build/extract.py` (streams from the archive into the cache; it can take a few minutes), then estimate:
- **max HR:** the highest sustained 30 s HR in hard races or intervals (not single spikes);
- **LTHR:** the average of the last 20 min of a hard 10K, or ~95% of a hard half marathon's average; **LT1** ≈ 85–87%
  of LTHR (the least certain value: say so); resting HR from the watch (COROS `queryRestingHeartRate`) or ask;
- **zones** anchored on LTHR (Friel's running zones) with Z1 ending at LT1;
- **threshold pace:** from the watch (COROS fitness overview) or a recent 10K pace + ~5 s/km.
Show the numbers with the evidence and let the user correct them. Then write `config.json` (validate it:
`python3 build/validate.py config.json`), with `modules` for what they use and `sports` for other sports (see
`config.example.json`).

## 4. The athlete file

Write `ATHLETE.md`: who they are as a runner, goals, constraints (days, other sports), injuries, what the data showed
in step 3, and the decisions taken. Short sections; every review reads it first, so keep it current. Add goal races to
`data/races.json → goals`.

## 5. First data and pages

Run the `sports-refresh` skill (recent runs since the archive, watch data if any), then look at the pages with the
user and explain what each shows (docs/pages.md). Past races: ask which runs were races and confirm them in
`races.json`. No plan yet: offer a first run review, which builds one with them.

Don't commit anything unless the user asks.
