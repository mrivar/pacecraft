# The setup interview

What the `sports-setup` skill asks a new athlete, why, and where each answer goes. The agent runs it as a short
conversation: **at most three questions at a time, each with a default**, skipping what the data or an earlier
answer already settles. Only the essentials are asked during setup; everything else starts from a default, is
listed on the setup page (guide.html) and can be changed any time by asking the agent.

## The essentials (asked during setup)

The keys are the ones `data/setup.json → answered` records and guide.html shows.

| Key | Ask | Details below |
|---|---|---|
| `running` | Running now: years running, typical weeks, longest run lately (the data often answers it: confirm instead of asking) | 1 |
| `goal` | The main goal: a race, a time, a first distance, consistency, a comeback | 5 |
| `races` | Planned races with dates, distance, road / trail, target, A / B / C | 6 |
| `days` | Days a week to run, days never possible, long-run day | 7 |
| `health` | Injuries in the last 2 years, current niggles | 8 |
| `sports` | Gym and other sports: which, which days, recorded where | 2 |
| `apps` | Watch brand, phone (iPhone / Android), Strava subscription?, the gym app (if any) | 3 |

## Later (a default until the athlete changes it)

| Key | Default |
|---|---|
| `units` | metric (imperial if they talk in miles), the computer's timezone, season starting in September |
| `coaching` | explain the why, flexible about moving sessions |
| `reviews` | weekly, when the athlete asks |
| `watch` | ask before each push to the watch |
| `scores` | none, until a pain recurs (then offer a daily score, docs/plugins.md → Examples) |
| sex | not set (the load formula's default weighting) |
| quality day, time per session, fixed commitments | from the days answer; refined at the first plan |

The sections below are the full reference: what each answer is for and where it goes.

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
| Gym / strength: logged where? which days, and where (gym, home, bodyweight)? priorities, ranked: injury-proofing for running · general strength · muscle / looks · health / longevity (`docs/coaching.md` → Strength plans)? | `sources.strength` (`routes.py --gym`), `ATHLETE.md` → Strength (the plan's strength questions then skip what's there) |
| Team sports (football, basketball…): how often, which day, recorded on the watch? Should they count in the training load? Can they replace a run that day? | `sports.load` (with `play_hr` for on-court minutes, `days` for the weekday it can replace a run), the plan's `open` weeks and `swaps`, `ATHLETE.md` → Constraints |
| Other sports (climbing, cycling, swimming, padel…): shown on History (a tab per sport) and the calendar? | `sports.strava` / `sports.coros` mapping, `sports.calendar` |
| Any sport logged only in an app (a habit tracker)? | `sports.day_logs` + a script in `config.json → refresh` |

## 3. Apps and devices

| Ask | Then |
|---|---|
| Watch (COROS, Garmin, Polar, Suunto, Apple Watch, Xiaomi, Samsung, Huawei, phone only, other)? Phone (iPhone, Android)? A Strava subscription? | The route for new runs and recovery: `python3 build/routes.py <watch> --phone <ios\|android> --strava <yes\|no>` lists the ways in, best first, with the steps; the athlete picks one (default: the first). Its `config.json → sources`, its guides, its check (`connectors.py check-run`); `data/setup.json → devices` |
| Strava: archive downloaded? Since when on Strava? | Archive → `strava-export/` (the history). No Strava at all → the watch's own export (Garmin, COROS, Suunto…) into `activity-files/` |
| The gym: logged in Hevy (with or without Pro), Strong, Fitbod, JEFIT, on the watch only, or nowhere? | `python3 build/routes.py --gym <app> --pro <yes\|no>`: the connector and its steps (a key, or the app's export into `strength-files/`); `sources.strength`, `data/setup.json → devices.gym` |
| Anything else you track (sleep app, pain or mood in a habit tracker)? | a plugin or day log later (`docs/plugins.md`); noted in `ATHLETE.md` |
| Which to connect now, which later? | connect now only what's needed for the first build; the rest is listed in `ATHLETE.md` → Next steps |

For each connection the agent checks it works (a cheap MCP call, the key, the folder) before moving on.

## 4. Settings from the data

With the archive in place the agent runs `build/extract.py` and estimates, showing the evidence: max HR (sustained
30 s peaks in hard efforts), LTHR (last 20 min of a hard 10K, or ~95% of a half's average), LT1 (~85–87% of LTHR, the
least certain), zones anchored on LTHR, threshold pace (watch, or 10K pace + ~5 s/km), and the reference HR for the
"pace at N bpm" fitness trend (LT1 − 5, rounded down to 5; a fixed choice, kept for good). The athlete confirms or
corrects. → `config.json → hr` (with `hr.ref`), `threshold_pace_s_per_km`; the evidence → `config.json → hr.note` and `ATHLETE.md`.

**When the runs can't give them** (no HR recorded, no hard efforts, no archive yet), `build/zones.py` turns what the
athlete knows into the same `hr` block, with a note saying where it came from. Most to least certain:

| What they have | Command | How the zones follow | `setup.json → zones` |
|---|---|---|---|
| Zones from their watch, app, lab or coach | `--zones 150,157,165,171` (tops of Z1–Z4) | as given; LT1 = top of Z1 | `athlete` |
| A threshold HR (lab test, or the watch's estimate) | `--lthr 172` | Friel's running zones: Z1 < 85% of LTHR, Z2 85–89%, Z3 90–94%, Z4 95–99%, Z5 ≥ 100% | `athlete` |
| A 30-minute test run: rested, alone, as hard as they can hold; average HR of the last 20 min ≈ LTHR (Friel) | `--test30 168` | as LTHR | `athlete` |
| A max HR they trust | `--max 190` | LTHR ≈ 90% of max (rule of thumb), then Friel | `estimate` |
| Only their age | `--age 40` | max = 208 − 0.7 × age (Tanaka et al. 2001, about ±10 bpm for one person), then as max | `estimate` |

`--rest N` adds a known resting HR (else 60, marked as a guess: it only weights the load formula); `--write` puts it in
`config.json` and `data/setup.json`. An estimate is replaced as soon as a test or the runs' own HR allow.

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
Constraints, Strength, Health, Preferences, Next steps, Decisions) and the goal races; pulls the recent runs from
Strava and builds the pages the same day; estimates the zones; and ends with what the athlete came for, usually a
first plan (`sports-plan`, from these answers and `docs/coaching.md`). When the archive arrives later, the zones are
estimated again from the full history.
