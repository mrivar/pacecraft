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
