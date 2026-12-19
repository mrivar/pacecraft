---
name: sports-strength-review
description: pacecraft skill. Say "How's the gym going?" - Review the strength training (Hevy) and adjust the strength plan - adherence, muscle balance, progression of the main lifts, effort (RPE, rests) and how the gym fits with the running. Writes a review on strength.html and, if something changes, a new entry in data/strength_plans.json; Hevy routine changes are only proposed. Use at the end of each running block, or whenever the user asks how the gym / strength / lifting is going or wants to change the strength plan. Fullest with a gym log (Hevy); without one it reviews from what the athlete says.
---

**No `config.json` yet** (or `data/setup.json` not done): run `sports-setup` instead, with this request as where it
ends.

Review the strength side of the project folder (`config.json → sources.strength = "hevy"`). **Read the athlete file
first** (`ATHLETE.md`, or `config.json → athlete_file`) (their strength priorities, plan history, injuries; they win over everything here), then
`docs/metrics.md` → Strength (patterns, focus, leg sessions, watch sets, e1RM, balance) and `docs/sources.md` → Hevy
API. Then the current plan (the last entry of `data/strength_plans.json`, shown on plan.html → Gym), the leg programme
(`data/plan.json → leg_rx`, `leg_routines`; plan.html → Gym too) and **the latest entry of
`data/strength_reviews.json`** (each of its `watch_next` items gets answered in this review's `follow_up`). With no
earlier review, this one sets the reference numbers: say so. Advice follows `docs/coaching.md` → Evidence first
(cite it, say how strong it is, look up what the doc doesn't cover) and → Injury-prevention strength for runners
(check that the athlete's injury history, open pains and other sports are covered, and that the sessions are being
done: adherence is what the failed runner trials lacked) and → Strength plans (the dose of their top priority: sets
per muscle a week, reps, reps in reserve; whether the layout still fits their gym days).

**No gym log** (`config.json → sources.strength` not set): the strength plan still shows on plan.html → Gym, but there
is nothing to measure. Ask how it's going (sessions a week, what felt hard, pain) and change the plan only from what
they say; suggest logging (`python3 build/routes.py --gym`) if they want reviews with numbers.

**When:** at the end of each running block (the week `plan.json → phase` changes), or when asked. The weekly run
review only checks leg sessions done vs planned; everything else about strength lives here.

## 1. Data and the athlete's input

- Run the `sports-refresh` checklist first, unless it ran today.
- Window: from the last strength review (or the current plan's date) to today; compare with the same length before.
- From the user: pain or niggles (where, which exercise, 0–10), sessions that felt off, wishes, equipment or gym
  changes. Ask **one** short question if something decisive is missing; otherwise state assumptions.
- Data: `data/strength.json` (sessions with sets `[kg, reps, s, rpe]`, focus, regions, `hr`, `watch`), `data/runs.json`,
  `data/health.json`, strength.html for the charts.

## 2. What to look at

Quote numbers; name sessions by date and routine.

1. **Adherence:** sessions a week vs the plan (with a `schedule`: the gym sessions' ✓ / ✗ on plan.html), the routine
   rotation (did one get skipped?), leg sessions vs plan.html,
   any muscle group untrained for 10+ days, breaks and why.
2. **Balance** (strength.html → Balance, `BALANCE_REF`): pull : push ≥ 1, posterior : quads ≥ 1, single-leg ≥ ⅓ of
   knee/hip sets, calves ≥ 3 and legs ≥ 12 sets a week; trend vs the last review. Rules of thumb: a ratio slightly
   off for one block is a note, not a change.
3. **Progression:** e1RM per main lift: change vs the last review, stalls (3+ sessions flat or down), working sets in
   the plan's rep ranges.
4. **Effort (RPE ≈ 10 − reps in reserve):** vs the prescription (`leg_rx` by phase for the legs); flag leg sessions
   logged well above it; RPE coverage (exercises with an RPE / all).
5. **Rests and set times** (watch FIT files, strength.html → Effort and heart rate, there only once a gym session was recorded on the watch): median rest per movement (heavy
   compound sets want 2–3', accessories under 90 s is fine); list the sets *probably missing in Hevy*.
6. **Fit with running** (injury-proofing first): leg work within 48 h before a long run or quality session (shouldn't
   happen); the run after a leg day (HR residual, pace at the reference HR) and HRV the next morning; other sports in the window
   as extra load (`strength.json → other_sports`); any pain score the athlete tracks.

## 3. Decide

Use the athlete's priority order (the athlete file). Prefer one or two small changes (a set more or less, an exercise swap,
rest times, a rep range) over rewriting the plan. Anything touching the legs must fit the running block.

- **Plan changes** go into a **new** entry in `data/strength_plans.json` (copy the last one, `schedule` and `legs`
  included, change what changed, fill `summary` and `changes`; never edit an older entry). Leg programme changes go into `data/plan.json → leg_rx` /
  `leg_routines`. Routine rows are `[exercise as in Hevy, sets × reps, note]`; a note holding a link is `{"html": …}`.
- **Hevy routines: never create or update a routine or exercise without asking first.** Propose the exact change,
  discuss it, and only after a yes `PUT /v1/routines/{id}`. Routine notes are write-only (resend them in full; ask the
  athlete to paste the current ones if you don't have them); rest timers don't survive a `PUT` (tell the athlete to
  check them in the app).

## 4. Record

Insert the review at the top of `data/strength_reviews.json` (create `{"entries": []}` the first time):

```json
{"date": "YYYY-MM-DD", "window": {"from": "YYYY-MM-DD", "to": "YYYY-MM-DD"},
 "verdict": "one or two sentences, **bold** allowed",
 "numbers": [["Sessions / week", "2.4", "2.1"], ["Pull : push", "1.05", "0.97"]],
 "wins": [{"t": "short headline", "d": "one line of detail", "more": "optional fold"}],
 "flags": [{"t": "…", "d": "…"}],
 "changes": ["plan changes, or empty"],
 "hevy": ["routine changes: proposed / agreed / sent, with the date"],
 "watch_next": ["what to check next time"],
 "follow_up": [{"item": "last review's watch item", "outcome": "how it went"}]}
```

`numbers` always carries: sessions / week, leg sessions vs planned, the five balance ratios, e1RM of each main lift,
RPE coverage, median rest on main lifts (and any pain score the athlete tracks). Validate
(`python3 build/validate.py data/strength_plans.json`), rebuild (`cd build && python3 build.py`) and look at
strength.html (`skills/sports-refresh/scripts/shot.sh strength`, light, dark, 390 px), and plan.html → Gym when the plan changed. An observation only for
something that matters to the running too (pain, a long break).

## 5. Report

Short: the verdict, the numbers that moved, wins and flags, the proposed changes (and which need a yes for Hevy),
what to watch. Don't commit anything unless the user asks.
