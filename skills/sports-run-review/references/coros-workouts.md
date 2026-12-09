> The examples use an athlete with LT1 = 155 bpm: easy targets are 120–LT1 (`config.json → hr.lt1`), quality paces come from the plan.

# COROS workout templates (createScheduledWorkout / updateScheduledWorkout)

Running = `sportType: 1`. Times in seconds, distances in metres, pace in **seconds per km** (4:35/km = 275).
Names and descriptions are shown on the watch as written: plain English, say what to do and why, mention the
leg day / football swap when relevant. Never put internal labels or IDs in them.

**Names start like the athlete's Strava names (agreed 2026-11-26)**, so a session can be found later by the same name on
both. COROS passes the name on to Strava. Form: `🏃 <session> · <optional notes>`. The 🏃 always goes first (the athlete
puts it on every run). The part before the `·` is the session type + structure as the athlete writes it; anything after
a `·` is free (`· checkpoint`, `· at 4:10`). Paces and HR targets otherwise go in the description.

| Session | Name |
|---|---|
| Easy | `🏃 Easy 40'`, `🏃 Easy 35' + 4 strides` |
| Threshold | `🏃 Threshold 2×8'`, `🏃 Threshold 5×5' · at 4:35` |
| Distance reps (CV / 10K pace) | `🏃 CV 5x1km · checkpoint`, `🏃 CV 2x3km` (not `5×1 km at 4:10`) |
| Long run | `🏃 Long Easy 13km`, `🏃 Long Easy 65'` (not `Long run 13 km easy`) |
| Race | left as is for now: on Strava races are named `13K <race> <time>`, without 🏃, and renamed after the race |

The athlete adds the place themselves when travelling (`🏃 Easy 25' at CPH`).

**Even-pace reminder (agreed 2026-11-05):** every quality session (threshold, 10K/half/marathon-pace reps, distance reps,
steady finishes) gets a short line in its description saying to hold the same pace on every rep, the last one included,
and not to speed up at the end. On 5 Nov 2026 the last threshold rep went from 4:24 to 3:54/km (HR 188, above LTHR),
which turned the session into a VO₂max one and pushed the load mix towards anaerobic. Races are excluded: a race plan
says where to push, and the controlled-race descriptions already say when to open up.

Targets used in this plan (the athlete's zones, `config.json → hr`):
- Easy / long / warm-up / cool-down: **heart rate 120–155** (`intensityType: 1`, absolute range).
- Strides: pace 220–250 s/km, 20 s; recovery 60 s at HR 100–150.
- Threshold: pace per plan.html paces table (currently 4:30–4:45 → 270–285).
- 10K pace 4:18–4:22 → 258–262; 1 km reps 4:08–4:15 → 248–255; half-marathon pace 4:33–4:40 → 273–280; marathon pace 5:15–5:25 → 315–325.
Update these if the paces table on plan.html changes.

## Easy run (time based)
```json
{"sportType":1,"courseName":"Easy 40'","courseDescription":"Easy run, heart rate 120–155 bpm. Slow down or walk briefly if HR climbs.",
 "sections":[{"sectionType":2,"targetType":2,"targetValue":2400,"intensityType":1,"intensityValueStart":120,"intensityValueEnd":155}]}
```

## Easy + strides
```json
{"sportType":1,"courseName":"Easy 40' + 6 strides","courseDescription":"40 minutes easy at 120–155 bpm, then 6 strides: 20 seconds fast but relaxed, 1 minute easy between.",
 "sections":[{"sectionType":2,"targetType":2,"targetValue":2400,"intensityType":1,"intensityValueStart":120,"intensityValueEnd":155},
  {"intervalGroup":true,"repeats":6,"sets":[
    {"sectionType":2,"targetType":2,"targetValue":20,"intensityType":2,"intensityValueStart":220,"intensityValueEnd":250},
    {"sectionType":3,"targetType":2,"targetValue":60,"intensityType":1,"intensityValueStart":100,"intensityValueEnd":150}]}]}
```

## Threshold intervals (e.g. 5 × 5' / 1' jog)
```json
{"sportType":1,"courseName":"Threshold 5×5'","courseDescription":"15' easy, 5 × 5 minutes at threshold (4:30–4:45/km, comfortably hard, HR up to ~178) with 1 minute easy jog, 10' easy. Same pace on every rep, the last one included: don't speed up at the end. Finish feeling you could do 2 more. Leg day (heavy) this evening.",
 "sections":[{"sectionType":1,"targetType":2,"targetValue":900,"intensityType":1,"intensityValueStart":120,"intensityValueEnd":155},
  {"intervalGroup":true,"repeats":5,"sets":[
    {"sectionType":2,"targetType":2,"targetValue":300,"intensityType":2,"intensityValueStart":270,"intensityValueEnd":285},
    {"sectionType":3,"targetType":2,"targetValue":60,"intensityType":1,"intensityValueStart":100,"intensityValueEnd":155}]},
  {"sectionType":4,"targetType":2,"targetValue":600,"intensityType":1,"intensityValueStart":120,"intensityValueEnd":155}]}
```

## Distance reps (e.g. 6 × 1 km / 2' jog)
Same shape: warm-up 900 s, interval group with `targetType: 1, targetValue: 1000` at pace 248–255, recovery `targetType: 2, targetValue: 120`, cool-down 600 s.

## Long run with steady finish (distance based)
```json
{"sportType":1,"courseName":"Long run 15 km","courseDescription":"Long run, easy at 120–155 bpm, with the last 10 minutes steady (5:30–5:45/km).",
 "sections":[{"sectionType":2,"targetType":1,"targetValue":13300,"intensityType":1,"intensityValueStart":120,"intensityValueEnd":155},
  {"sectionType":2,"targetType":2,"targetValue":600,"intensityType":2,"intensityValueStart":330,"intensityValueEnd":345}]}
```

## Race day
One section, distance = race distance, pace range = race plan (e.g. 10K 258–265). Description = the race-day plan from plan.html (start pace, when to push, warm-up, fuelling).

## Dropped workout placeholder (MCP can't delete)
Keep the existing sections, rename to `"Football day: no run today"` (or "Rest day: no run today"), and explain in the description where the run went. Tell the user to delete it in the app.
