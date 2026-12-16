---
name: sports-plan
description: pacecraft skill. Say "I want a plan for ..." - Build a training plan with the athlete - the first one, or a new one for a new goal (a race, a distance, a comeback, base building). Starts from what the last 12 weeks of running show, agrees the goal, days and constraints, shows a draft of the whole plan (phases, weekly km, long runs, quality, strength) and writes data/plan.json only after the athlete says yes. Use when the user wants a plan, a new plan, a plan for a race, or to start over; the weekly adjustments of an existing plan are sports-run-review.
argument-hint: "[goal, e.g. 'Valencia half 15 March', 'first marathon in autumn', 'back after injury']"
---

Build a plan for the project folder. **No `config.json` yet?** Then the athlete isn't set up: run the `sports-setup`
skill, with this request as where it ends (`data/setup.json → asked`); it comes back here at its last step.

Read the athlete file first (`ATHLETE.md`, or `config.json → athlete_file`), then `docs/coaching.md` (Evidence first,
Principles, Injury-prevention strength) and, if there is one, the current `data/plan.json` and the latest
`data/reviews.json` entry. **Evidence first:** every choice in the draft that rests on research says so, with how
strong it is; anything the doc doesn't cover, look up and check first.

Keep the conversation light: the athlete wants a plan, not a questionnaire. Ask only what the files and the data
don't already answer, **at most three questions at a time**, each with a default they can accept with "ok"
(multiple choice where the agent supports it).

## 1. Where they are

- `python3 build/plan_start.py`: the last 12 full weeks (km, runs, longest run, easy runs under LT1), the typical
  week and long run, and the longest run of the last 30 days (the spike baseline).
- Data older than the refresh? Run `sports-refresh` first, unless it ran today.
- Say it back in two or three sentences ("You've run about 30 km a week over 3 runs, long runs around 12 km, mostly
  easy"). Without HR yet (history still arriving), say the easy share is unknown and that the zones are provisional.
- A gap of more than two weeks, or volume well below their usual: ask why (injury, illness, life) before planning
  on it.

## 2. The goal and the frame

Take from the athlete file what's there; ask for what's missing:
- **Goal:** race (name, date, distance, road / trail and climbing, target time if any) or a goal without a date
  (consistency, a first 10K, a comeback). A race → `data/races.json → goals`. Other races on the way: B / C.
- **Days:** how many days a week to run, days that are never possible, long-run day, quality day.
- **Other training:** team sports (fixed days? `config.json → sports.load`), gym days, other sports.
- **Health:** current niggles and past injuries (from the athlete file; ask only if it says nothing).

A new plan for an athlete who already has one: start from the current plan and the reviews (what worked, what was
too much), and keep the weeks already run.

## 3. The draft

Build it with `docs/coaching.md` → Principles: phases (base → build → peak, shortened to the time left, with the taper as the last week or two of the last one),
weekly volume from where they are now with gradual steps and a lighter week every 3–4, long runs within the spike
rule where the calendar allows (say which planned runs are spikes and why they can't be avoided), one quality
session a week once there's a base, mostly easy running by HR, and **injury-prevention strength** (two short
sessions a week picked by their injuries, other sports and terrain; `docs/coaching.md` → Injury-prevention strength
for runners). Too little time to the race for a safe build: say so plainly, with the evidence, and offer options
(a later race, a different target, run it easy).

**Show the draft in the chat before writing anything**, short:
1. One paragraph: the idea of the plan and why.
2. A table, one row per week: week of, phase, km, long run, quality session, note (deload, race, spike).
3. A typical week: which day holds what.
4. Paces / HR for each kind of run (easy by HR; quality paces from `threshold_pace_s_per_km` or a recent race).
5. What's provisional (zones from a few weeks of data or from a formula, history still arriving) and when it gets
   checked again. Zones from a formula (`data/setup.json → zones: "estimate"`): make the first hard session the
   30-minute test (`build/zones.py --test30`), and keep the quality sessions by pace or feel until it's done.

Then ask: "Shall I write it like this, or change something?" Change it as often as they like.

## 4. Write it

Once they say yes: write `data/plan.json` (`weeks` with `start`, `phase`, `km`, `long_km`, `days`; `phases`,
with `like: base / 10k / half / marathon` on every phase with another name (build, peak…), so it gets that
phase's load targets and score rules; a taper isn't a phase: its weeks stay in
their block with `label: taper`, so their load mix isn't judged, `load_targets` if they differ from those, `paces`, `rules`, `intro`, `templates`, `leg_routines` or the
strength plan when the strength module is on; formats in `docs/data.md` and `schemas/plan.json`), the goal races in
`data/races.json`, and the decisions with their reasons in the athlete file → Decisions. Then
`python3 build/validate.py data/plan.json data/races.json` and rebuild (`cd build && python3 build.py`). Look at
plan.html (phone width, light and dark: `skills/sports-refresh/scripts/shot.sh plan 390`).

## 5. The watch and what happens next

- COROS (`config.json → sources.workouts_out = "coros_mcp"`): offer to put the first 1–2 weeks on the watch
  (`skills/sports-run-review/SKILL.md` → Pushing to the watch); send them only after a yes.
- Tell them how it goes from here, in two sentences: a short review every week ("how did the week go?") that adjusts
  the next weeks, and pain reported any day, not only at reviews.
- During setup: mark the plan done in `data/setup.json` and rebuild the guide page (`python3 build/guide.py`).

Don't commit anything unless the user asks.
