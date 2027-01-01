---
name: sports-run-review
description: pacecraft skill. Say "How did the week go?", "my calf hurts", "I finished my race" - Review how the running plan is going and adjust it. Modes - weekly check-in (planned vs actual, easy-run discipline, load balance, readiness; adjust the next weeks and push them to the watch), block review (end of a training phase - fitness trends, paces, zones, the next block), race debrief and checkpoints. Use whenever the user asks how training is going, reports pain, illness, missed runs or fixed dates, wants the next sessions on the watch, or finished a race. A first plan or a plan for a new goal is sports-plan.
argument-hint: "[weekly | block | race] [notes, e.g. 'left calf sore', 'away 3-10 May']"
---

Coach the plan of the project folder. **No `config.json` yet** (or `data/setup.json` not done): run `sports-setup`
instead, with this request as where it ends. **No plan yet** (`data/plan.json` has no weeks), or the athlete wants a
new one for a new goal: run `sports-plan`. **Read the athlete file first** (`ATHLETE.md`, or `config.json → athlete_file`) (goals, constraints, injuries,
decisions: they win over everything here), then `docs/coaching.md` (the method: principles, adjustment rules, review
modes, how a review is recorded), `data/plan.json`, and the **latest entry of `data/reviews.json`** (start from what it
flagged, changed and said to watch: each `watch_next` item gets answered in this review's `follow_up`).
`docs/metrics.md` has every definition. Apply the plan's own rules consistently instead of improvising.
**Evidence first** (`docs/coaching.md` → Evidence first): every recommendation says what research it rests on and how
strong that is; anything the doc doesn't cover, look up and check before advising.

## 1. Fresh data and the athlete's input

- Run the `sports-refresh` checklist first, unless it ran today.
- From the user's message take: pain (where, how bad 0–10, gone by the next morning?), illness, missed or moved
  sessions, travel, fixed dates (matches, races), how sessions felt. If something decisive is missing, ask **one**
  short question; otherwise go on and state the assumption.
- **Settings changed since the last review** (`data/settings_log.json`, written by the pages' Settings dialog, newer
  than the last `reviews.json` entry): name each one and its reason, and read the numbers it moves accordingly (a
  higher LT1 makes more runs easy, a new reference HR restarts the pace trend, new zones move time in zone). Never
  report such a jump as a change in fitness. A change that looks wrong for the evidence: say so, and propose the value.
- **Team-sport dates** (a sport in `config.json → sports.load`: football, basketball…): dates the athlete gives are
  fixed. Record them in `plan.json → sport_dates → <sport>` (anything to remember in `sport_notes`), put the match in
  that week (`{"t": "<sport>", "txt": …}` on its day) and rearrange the week as `plan.json → swaps → <sport>` says (or
  agree how with the athlete the first time, and write it there). Weeks that may still take it list it in `open`.
- **Pain, always** (`docs/coaching.md` → Pain: ask, log, follow up): if they said nothing about pain, fold it into
  that one question ("any pain or niggles this week?"). List the open pain observations (no *Resolved* point yet)
  and ask how each one is now. Every pain mentioned gets an observation or a dated update to its open one. If
  `data/scores.json` exists: scores since the last review at or above their limit are flagged and asked about; add
  any score the athlete reports to it. For a pain
in an area the athlete's strength work doesn't cover, suggest the matching exercise from `docs/coaching.md` →
Injury-prevention strength, with its evidence level.

## 2. No plan yet?

The first plan, or a new one for a new goal, is the `sports-plan` skill: run it instead of a review.

## 3. Pick the mode

If the user doesn't say, choose by date (phases in `plan.json`, goal dates in `races.json`): **weekly** by default
(a week or more since the last review), **block** the week a phase ends, **race** when one happened since the last
review. Several at once (race + block): in that order, one review entry.

## 4. Weekly check-in

For each plan week since the last review, compare the plan with `data/runs.json` (and load sports / gym): volume;
**easy discipline** (easy and long runs under the easy rule, `runs.json → easy_share`: name them with pace, median HR
and % ≤ LT1; praise the ones that stayed easy); **load balance** (`data/load.json`: the 28-day verdict, shares vs the
phase targets, the 7-day mix; with `low_sample` mention it but don't adjust on it alone; a status `near_short` / `near_over` is close enough: mention it, change nothing; `verdict` null = not judged, `reason` says why:
in a taper or recovery week go by volume, the fast work kept and easy runs being easy; without heart rate leave
`load_balance` out of the review and go by pace, feel and volume); **quality** (reps at the
target pace, HR in range); **long run** drift (≥ 55'); **spikes** (`data/load.json → spikes`: a run more than 10%
longer than the longest of the previous 30 days, done or planned; for planned ones in the next weeks, propose a gentler
step where the plan allows it, docs/coaching.md → Principles); **readiness** (HRV below range 2+ nights, resting HR +5,
short sleep, illness signs); other sports and **gym vs the plan**: the planned leg and gym sessions (plan.html ✓ / ✗;
gym sessions come from `strength_plans.json → schedule`) done or not, and whether the sessions that load the legs
(`legs`: heavy / light) kept the running rules (quality day, 48 h+ before the long run). A week that needs a session
moved, dropped or lighter (a race, a cold, a match): `plan.json → weeks[].gym` (`{"thu": null}`, or another routine);
the strength plan itself changes only in `sports-strength-review`.

Then adjust with `docs/coaching.md` → Adjustment rules and *What to cut first*: suggest the cut with its reason and
decide it with the athlete. Prefer small changes over rewriting blocks. Edit `data/plan.json` (recompute `km` per
week; week notes as in `AGENTS.md` → Conventions), rebuild, push the next 1–2 weeks to the watch (below), and add an
observation only for an event that stands out.

## 5. Block review

Everything in the weekly check-in, plus over the phase (see `docs/coaching.md` → Review modes): trends (pace at the reference
HR, HR at fixed paces, drift, zone shares, km achieved vs planned); `python3 build/v150_compare.py` and the switch
rule in `docs/metrics.md`; the next phase's `load_targets`; paces (`plan.json → paces`) if fitness moved; zones
(`config.json → hr`) after a race or an LT1 drift test, then rerun `metrics.py` and `build.py`; the next block's
steps, deloads and taper. Push its first 2–4 weeks to the watch. Record outcomes the athlete should remember in the
athlete file.

## 6. Race debrief

Start from the race's page (`run.html#race-<date>`: plan vs run, rating, editions). From `runs.json` (`splits`, `best`, `avg_hr`) and the race plan (`races.json → goals[].plan`, `splits`): result vs
target, pacing (halves, where it faded), HR vs the plan's ceilings, conditions if known. Confirm the race in
`races.json`. An observation with Result · Pacing · What it says, and its `brief` (worked, cost, next: the
lines on top of the race's page). A race on a new course: `python3 build/streets.py` lists the area its map's streets need; offer
`--fetch` (it tells OpenStreetMap's server where the race was); virtual races and group runs get `own_course` in `races.json`. Update the next targets if the result changes them.
Checkpoint sessions before a goal race (A / B / C rules in the race plan) are judged in that week's review; once the
athlete agrees, update `races.json` (target, plan, which `splits` column is the goal) and the race workout.

## 7. Pushing to the watch (COROS)

Read `references/coros-workouts.md` for the workout templates. Always read the schedule for the range first
(`queryTrainingSchedule`); never duplicate; change an existing workout with `queryScheduledWorkoutDetails` →
`updateScheduledWorkout` (full replacement). The MCP can't delete or move: rename a dropped workout ("… no run
today"), create the replacement, and tell the user which ones to delete in the app. Strength can't be created: put leg
and gym sessions in the description of that day's run. Dates within 90 days. Push only what's been reviewed; anything unusual
(bulk rewrites, past dates) is confirmed with the user first.

Write each pushed run's name and steps into its plan.json session too (`name`: the workout's name without the 🏃, `steps`:
its lines, e.g. `15' warm-up`, `3×2 km at 4:20`, `3×2'30'' jog`, `10' cool down`), so the athlete's calendar shows the
same workout as the watch (docs/calendar.md).

## 8. Report and record

Lead with the verdict in a sentence, then what happened (planned vs actual), flags, what changed and why, what's on
the watch, what to watch next week. Name runs and dates; quote numbers from the data, never estimates. Not medical
advice: pain beyond the pain rule → suggest a physio. Say which pains are being followed and how they're going, and
end with the standing invitation: tell me about any pain as soon as it appears, between reviews too.

Then insert the review at the top of `data/reviews.json` as in `docs/coaching.md` → Recording a review (`weeks` must
list every week covered), run `python3 build/validate.py data/reviews.json data/plan.json`, and rebuild
(`cd build && python3 build.py`).

Don't commit anything unless the user asks.
