# Strava MCP: the agent's steps

Quirks of the server: `docs/sources.md` → Strava MCP. Snapshot formats: `schemas/`.

## activities

New runs → `data/snapshots/runs_strava_<today>.json` with `"source": "strava"`.

`strava.list_activities(range_start = 30 days back, include_tags=true, first=100)`, keep `sport_type == "Run"`.
Thirty days, not only since the last snapshot: runs get renamed or re-tagged days later. Fields: id, name, start_local,
distance, moving_time, elapsed_time, elevation_gain, relative_effort, tags, coros_label_id, gear_id (null if none).
**Names verbatim**, emoji included.

**Renames and re-tagged shoes:** compare each run's name and `gear_id` with the newest snapshot holding its id
(`runs_*`, or the older `strava_runs_*`). Any that differ go into today's snapshot too, with the full row (later
snapshots override by id); say so in `notes`. Don't edit older snapshots.

Note other sports in the report (the run review needs them); they come in with `other_sports`.

## gear

Shoes → `data/snapshots/gear_strava_<today>.json` with `"source": "strava"`, only when something changed: a total, name or
retired flag, or a run's `gear_id` that isn't in the shoe list (a new pair). `strava.get_gear(gear_types=["Shoe"])`.
A shoe with no km yet has no `total_distance`: store 0. Report any active shoe past `config.json → shoes.limit_km`
(or newly past `warn_km`).

## other_sports

Names and Strava ids of the other sports' sessions → `data/snapshots/strava_other_<today>.json`.
`strava.search_activities` for the sports in `config.json → sports.coros` (and strength) since the last `strava_other`
date: `{id, name, sport_type, start_local}`. metrics.py puts them on the watch's records starting within 3 minutes.

## strength

Gym sessions set by set → `$SPORTS_CACHE_DIR/strava_strength/<today>.json`, then a script makes the snapshot. You copy
Strava's answers into the file yourself, so copy them exactly and let the script check them.

1. `strava.search_activities(sport_types=["WeightTraining", "Workout", "Crossfit"], start_date_min=…)`: 30 days back
   (sets get edited later, as runs get renamed); the first time, the whole history (page with `offset` while
   `has_next_page`). Keep id, name (verbatim), start_local, elapsed_time.
2. `strava.get_strength_workout_details(activity_ids=[…])`, at most 20 activities a call.
3. After each call, add its activities to the file: `{"fetched": "<today>", "activities": [{id, name, start_local,
   elapsed_time, "exercise_sets": <the tool's list, verbatim>}]}`. Don't convert anything: values stay as the display
   text the tool gives ("60.0 lb", "55s"). A long first pull: one call at a time, writing as you go, so no answer is
   copied from far back in the conversation.
4. `cd build && python3 -m sources._strava_strength --counts`. It writes `strength_strava_mcp_<today>.json` with what
   changed and lists each activity of today's file with its number of sets: compare them with the tool's answers and
   fix any that differ. Also act on what it prints:
   - *skipped* (an entry it can't read): fix the entry and run it again;
   - *sets differ between two pulls*: fetch that activity again; if Strava's answer is the new one it was an edit,
     else correct today's file;
   - *not read* (a weight, time or distance in a form it doesn't know): report it, and add the form to
     `_strava_strength.py`;
   - *the same session*: two Strava activities of one session (the watch and an app both send it); the one with more
     sets is kept. Nothing to do.

Activities with no sets are left out. Every set comes in as `working` (Strava keeps no warm-ups, RPE or notes); muscle
groups are Strava's. Limits: docs/sources.md → Strava MCP.
