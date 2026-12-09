# The setup interview

What the `sports-setup` skill asks a new athlete, why, and where each answer goes. The agent runs it as a
conversation, a few questions at a time, offering defaults ("most runners…") and skipping what the data already
answers. Nothing is final: every answer can be changed later by editing the file it went into, or by asking the agent.

## 1. You

| Ask | Why | Goes to |
|---|---|---|
| Running background: years running, typical weeks now, longest run lately | where a plan can start | `ATHLETE.md` → Context |
| Sex (optional) | the load formula weights HR differently for men and women | `config.json → sex` |
| Resting HR, max HR, a recent hard race (if known) | the zones; otherwise estimated from the data (step 4) | `config.json → hr` |
| Units, timezone, when the running season starts | how numbers and seasons read | `units`, `timezone`, `season_start_month` |

## 2. Sports to track

| Ask | Goes to |
|---|---|
| Running (always): road, trail, track? | `ATHLETE.md`; trail races get `kind: trail` in `races.json` |
| Gym / strength: logged where? which days? priorities (injury-proofing, strength, size…)? | `modules.strength` (Hevy), `ATHLETE.md` → Strength |
| Team sports (football, basketball…): how often, which day, recorded on the watch? Should they count in the training load? Can they replace a run that day? | `sports.load` (with `play_hr` for on-court minutes, `days` for the weekday it can replace a run), the plan's `open` weeks and `swaps`, `ATHLETE.md` → Constraints |
| Other sports (climbing, cycling, swimming, padel…): shown on the strength page and the calendar? | `sports.strava` / `sports.coros` mapping, `sports.calendar` |
| Any sport logged only in an app (a habit tracker)? | `sports.day_logs` + a script in `config.json → refresh` |

## 3. Apps and devices

| Ask | Then |
|---|---|
| Watch: COROS, Garmin, Apple, Polar, other? | COROS → recovery module and workouts on the watch (`modules.recovery: "coros"`). Others: runs through Strava; recovery through intervals.icu if they have (or want) a free account connected to their watch (`modules.recovery: "intervals"`, `INTERVALS_API_KEY`) |
| Strava: subscription (for the Strava MCP)? archive downloaded? | MCP connected → new runs automatically; no subscription → re-download the archive to refresh. Archive → `strava-export/`. No Strava at all → the watch's own export (Garmin, COROS, Suunto…) into `activity-files/`; new runs by dropping new files there |
| Hevy Pro (gym logs)? | `HEVY_API_KEY`, `modules.strength: "hevy"` |
| Anything else you track (sleep app, pain or mood in a habit tracker)? | a plugin or day log later (`docs/plugins.md`); noted in `ATHLETE.md` |
| Which to connect now, which later? | connect now only what's needed for the first build; the rest is listed in `ATHLETE.md` → Next steps |

For each connection the agent checks it works (a cheap MCP call, the key, the folder) before moving on.

## 4. Settings from the data

With the archive in place the agent runs `build/extract.py` and estimates, showing the evidence: max HR (sustained
30 s peaks in hard efforts), LTHR (last 20 min of a hard 10K, or ~95% of a half's average), LT1 (~85–87% of LTHR, the
least certain), zones anchored on LTHR, threshold pace (watch, or 10K pace + ~5 s/km), and the reference HR for the
"pace at N bpm" fitness trend (LT1 − 5, rounded down to 5; a fixed choice, kept for good). The athlete confirms or
corrects. → `config.json → hr` (with `hr.ref`), `threshold_pace_s_per_km`; the evidence → `config.json → hr.note` and `ATHLETE.md`.

## 5. Goals

| Ask | Goes to |
|---|---|
| The main goal: a race, a time, a distance for the first time, consistency, a comeback, general fitness | `ATHLETE.md` → Goals |
| What else matters: injury-proofing, strength, weight, enjoying it | `ATHLETE.md` → Goals (they order the trade-offs) |
| How you'd like to be coached: firm, flexible, numbers or feel | `ATHLETE.md` → Preferences |

## 6. Races and competitions

| Ask | Goes to |
|---|---|
| Planned races: date, distance, name, road / trail (+ climbing), target time if any, priority (A = the goal, B/C = on the way) | `data/races.json → goals` (`target`, `distance_km`, `gain_m`, `summary`) |
| Past races worth counting (the agent proposes runs named or tagged as races) | `data/races.json → races` (`confirmed: true`) |
| Other dated decisions (e.g. "decide on the marathon in January") | `plan.json → checkpoints` |

## 7. Availability and constraints

| Ask | Goes to |
|---|---|
| Days a week for running, days that are never possible, long-run day, quality day | `ATHLETE.md` → Constraints; the plan's week templates |
| Fixed commitments (team training, gym days, work travel) | `ATHLETE.md` → Constraints; `plan.json → templates` |
| Time per session on weekdays and weekends | the plan's session lengths |

## 8. Health

| Ask | Goes to |
|---|---|
| Injuries in the last 2 years, current niggles, anything a physio said | `ATHLETE.md` → Health; a watch rule if needed; current niggles also as observations, followed up at each review |
| Anything to track daily (a pain score, sleep) | `ATHLETE.md`; a plugin later |

## 9. How the agent works with you

| Ask | Goes to |
|---|---|
| How often to review (weekly is the default), and on which day | `ATHLETE.md` → Preferences |
| Push the reviewed weeks to the watch automatically, or ask first? | `ATHLETE.md` → Preferences |

## Then

The agent writes `config.json` (validated with `build/validate.py`), `ATHLETE.md` (sections: Context, Goals,
Constraints, Strength, Health, Preferences, Next steps, Decisions), and the goal races; runs `sports-refresh`; shows
the pages; and offers the first run review, which builds the plan from these answers (`docs/coaching.md`).
