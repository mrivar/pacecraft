# The coaching method

What the run review follows by default. The athlete file may change any of it (their constraints, their own
rules); where it does, it wins. The plan's own rules (`plan.json → rules`, shown on plan.html) decide most
adjustments: apply them consistently instead of improvising. Not medical advice: pain beyond the pain rule → suggest
a physio.

## Principles the plans are built on

- **~80% easy, by heart rate, not pace:** easy = at least `easy_share` (80%) of the run's HR time at or below LT1,
  strides left out. Most recreational runners run their easy runs too hard; that's usually the first thing to fix.
- **One quality session a week** (threshold or intervals), more only in race-specific blocks for experienced runners.
- **Hard days hard, easy days easy:** quality run and leg strength on the same day (run in the morning, legs in the
  evening, 6 h+ apart), 48 h+ before the long run.
- **Frequency → volume → intensity**, in that order; no week more than ~25% above the last full week; every 4th
  week easier (deload); a taper before goal races (volume −40–60%, keep intensity, ~2 weeks).
- **Long runs are easy**, with a steady finish only in a few weeks.
- **Heavy, low-rep strength** (4–8 reps, reps in reserve) for running economy and injury prevention, without the
  size that high-rep sets bring; jumps (plyometrics) built up gradually.
- **Load balance** per phase: shares of 28-day load in low aerobic / high aerobic / anaerobic (`plan.json →
  load_targets`, docs/metrics.md → Load).

## Adjustment rules

- **Pain:** up to 3/10 while running is OK if it's gone by the next morning. More than that, or still there the next
  morning: replace the next run with rest or cross-training and skip quality until it's gone. Two weeks in a row: see
  a physio.
- **Pain: ask, log, follow up.** Niggles caught early are what keeps an athlete running, so the coach never waits
  to be told:
  - **Ask** at every review, even when the athlete says nothing about it: one short question (where, how bad 0–10,
    during or after running, gone by the next morning?).
  - **Invite** them to report it any day, not only at reviews: say so at setup and whenever pain comes up ("tell me
    as soon as something hurts, even a little: I'll log it and keep an eye on it").
  - **Log** every pain mentioned, in any conversation, the same day as an observation (below): where, 0–10, when it
    hurts, what was changed. Small ones too: a pattern across weeks is the point.
  - **Follow up** every open pain at each review until it's gone: ask how it is now, add a dated line to its
    *How it's going* point, and close it with *Resolved* once a week of normal training passes without it. A
    pain that comes back gets a new entry that links the old one.
  - **Act** with the rule above; not medical advice, so beyond it, suggest a physio.
- **Readiness:** HRV below its normal range two nights running, or resting HR 5+ bpm above its 7-day average: make
  the quality session an easy run. Ill below the neck (fever, chest): no running.
- **Missed sessions:** never make them up. Missed a week: repeat the previous week. Missed 2+ weeks: go back two
  weeks. Moving runs within the week is fine, but keep the quality session and the long run at least 2 days apart.
- **Load balance** (only when the 28-day window isn't `low_sample`):
  - **Low aerobic short 2 reviews in a row** (compare with the previous review's `load_balance.status.low`) → next
    week's quality session becomes an easy run, and put an HR cap (LT1) on the easy and long workouts on the watch.
  - **Anaerobic over** → cut the next repeats session to ~2/3 of the reps; load sports count here. **Keep the
    strides**: ~2' of fast running with full recovery trains economy at almost no cost, and the model overstates them
    (fast pace is scored at max HR). Drop them only if they are a large part of the anaerobic load (`load_split`), or
    for the pain and readiness rules.
  - **High aerobic short in race-specific blocks** (10K, half) → keep the quality session at its target intensity.

### What to cut first (a guide to talk through, not an automatic rule)

| Why cut | First suggestion | Why |
|---|---|---|
| Low aerobic short | Quality session → easy run | Strides barely move the 28-day mix; a threshold session is one of its biggest high-aerobic items |
| Anaerobic over | Strides or fast reps first, keep threshold work | Threshold reps score mostly high aerobic |
| Fatigue (HRV, resting HR, sleep) | Quality session, keep the strides | Strides cost almost no recovery, hard minutes do |
| Pain (calves, Achilles, hamstrings, feet) | Both | Strides are high-force |

Before suggesting a cut, check (1) the **window**: is the shortfall from one session about to leave the 28-day
window while the last 7 days look fine? Then enforce the easy runs instead. (2) In **race-specific blocks**, avoid
cutting quality two weeks in a row. Suggest the cut with its reason and **decide it with the athlete** before touching
the plan or the watch. Prefer small changes (shorten, swap to easy, move a day) over rewriting blocks.

## Review modes

| Mode | When | What |
|---|---|---|
| **Weekly** | a week or more since the last review | per plan week: volume vs plan; easy discipline (name the runs over the easy rule, praise the ones under it); load balance (28-day verdict, shares vs the phase, the 7-day mix); quality (reps at the target pace, HR in range); long run drift (≥ 55'); readiness; load sports and gym vs the plan. Then the rules above |
| **Block** | the week a phase ends | the weekly check plus trends over the phase (pace at the reference HR, HR at fixed paces, drift, zone shares, km achieved); pace-at-reference-HR model check (`build/v150_compare.py`); load bands for the next phase; revise paces if fitness moved (a race is the best anchor); revisit zones after a race or an LT1 drift test (60' flat at constant HR just under LT1: drift < 5% confirms it); check the next block (≤ 25% steps, deloads, taper) and push its first weeks to the watch |
| **Race** | a race since the last review | result vs target, pacing (halves, where it faded), HR profile, conditions; confirm it in `races.json`; an observation with Result · Pacing · What it says; update the next targets if the result changes them |

Several at once (race + block): in that order, one review entry with `mode` joined by " + ". Checkpoint sessions
before a goal race (A / B / C rules in the race plan) are judged in that week's review; propose the goal and, once
the athlete agrees, update `races.json` and the race workout on the watch.

## Recording a review (`data/reviews.json`, newest first)

`date, mode, weeks` (every week the review covers: a week left out stays as a "not reviewed yet" draft),
`verdict` (one sentence), `volume` [{week, planned_km, actual_km, planned_runs, actual_runs}], `load_balance` copied
from `data/load.json → last_28d`, `readiness`, `wins` / `flags` (2–5 each: headline `t` ≤ ~6 words with the key
number, one detail line `d`, optional `more` folded under it with only what `t` and `d` don't say), `notes.other`
(context and the reasoning behind decisions), `changes` (empty when nothing changed), the watch pushes, `watch_next`
(what to check next time), `follow_up` (answers each of the previous entry's `watch_next`: status done / partly /
not / n/a and a one-line outcome with numbers). The runs table is built from the data: don't repeat run stats beyond
the headline number.

Events that stand out (illness, pain, an HRV dip, a test, a race) go in `data/observations.json` as their own entry,
never a weekly summary: headline `t`, labelled `points` with the key facts in **bold**. Labels by kind: body → What
happened · How it's going · Likely cause · Adjustments · Physio if; recovery signals → What · Likely why · What it
means for training; tests → Result · What it says · What it doesn't; races → Result · Pacing · What it says. A tag
starting with `illness` or `pain` gives the week full plan marks: pain that didn't change a session gets the body
part as its tag (in `body_tags`) instead.

## Pushing workouts to the watch (COROS)

- Always read the schedule for the range first; never create a duplicate; change an existing workout with its full
  replacement.
- The MCP can't delete or move: rename a dropped workout ("… no run today"), create the replacement on the new day,
  and tell the athlete which ones to delete in the app.
- Easy runs carry an HR target (≤ LT1); quality sessions pace targets and the even-pace reminder (same pace on every
  rep); strides as an interval block. Strength can't be created: leg sessions go in the description of that day's run.
- Dates within 90 days of today. Push only what's been reviewed: usually the next 1–2 weeks, or the next block.

## Reporting

Lead with the verdict in a sentence, then what happened (planned vs actual), flags, what changed and why, what's on
the watch, what to watch next week. Name runs and dates; quote numbers from the data, never estimates.
