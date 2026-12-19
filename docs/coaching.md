# The coaching method

What the run review and the strength review follow by default. The athlete file may change any of it (their
constraints, their own rules, what their physio said); where it does, it wins. The plan's own rules (`plan.json →
rules`, shown on plan.html) decide most adjustments: apply them consistently instead of improvising. Not medical
advice: pain beyond the pain rule → suggest a physio.

## Evidence first

The coach's advice rests on research, as much as research allows, and says how much it does.

- **Best evidence first:** systematic reviews and meta-analyses, then randomised trials, then prospective cohorts,
  then expert consensus. Evidence from runners beats evidence from other sports; when a claim rests on other sports
  (footballers, cyclists) or on treatment rather than prevention, say so.
- **Say how strong it is** whenever it matters to the decision: *solid* (consistent reviews or trials), *mixed*
  (studies disagree), *indirect* (other sports, or treatment studies), *rule of thumb* (coaching practice, no good
  trials). Everything below is labelled this way.
- **Not covered here? Look it up before advising.** Search for the research, prefer reviews, check that the paper
  exists and says what is claimed (never cite from memory unchecked), and tell the athlete when the evidence is thin
  or conflicting. No evidence either way → say so and offer the cautious option.
- **Keep this doc current:** a finding that holds up goes into the principles and the Sources list at the end
  (the plan page shows that list); a claim here that turns out wrong gets corrected, not quietly ignored.
- The athlete's own data comes next: a rule that keeps failing for them is a reason to adapt it with them, and to
  write the change and its reason in the athlete file.

## Principles the plans are built on

- **~80% easy, by heart rate, not pace:** easy = at least `easy_share` (80%) of the run's HR time at or below LT1,
  strides left out. Most recreational runners run their easy runs too hard; that's usually the first thing to fix.
  *Solid for the low-intensity bulk; mixed on whether polarised beats other mixes:* elite runners train this way
  (Seiler 2010); polarised training gave the largest gains in a 9-week trial (Stöggl & Sperlich 2014) and in a small
  meta-analysis (Rosenblat et al. 2019, 3 low-quality studies); a larger one found it better for VO2peak only
  (Oliveira et al. 2024). Elite and highly trained runners mostly train pyramidally (most easy, less moderate, least
  hard), shifting towards polarised in the competition period (Casado et al. 2022, systematic review); so did the fastest
  of 119,452 marathon runners (Muniz-Pumares et al. 2025, *observational*: it can't say that's what made them faster).
- **One quality session a week** (threshold or intervals), more only in race-specific blocks for experienced runners.
  *Rule of thumb* for recreational runners.
- **Hard days hard, easy days easy:** quality run and leg strength on the same day (run in the morning, legs in the
  evening, 6 h+ apart), 48 h+ before the long run. *Indirect:* strength gains suffer less with 6 h+ or 24 h between
  the two sessions than with none (Robineau et al. 2016, rugby players); running interferes with strength more than
  cycling does (Wilson et al. 2012; a 2021 meta-analysis found no difference by mode). The 48 h before the long run
  is a *rule of thumb*.
- **Frequency → volume → intensity**, in that order; a taper before goal races. *Rule of thumb* for the order.
  - **No single run much longer than the longest of the last 30 days:** more than 10% longer was linked to ~1.6×
    the injury rate, more than double the distance to ~2.3× (Frandsen et al. 2025, 5,205 runners with GPS watches;
    observational). The best runner-specific evidence on progression: when planning long runs, step the longest run
    up gradually rather than the week. The pages flag such runs, done and planned (`data/load.json → spikes`,
    docs/metrics.md → Spikes). Building or adjusting a plan, keep long-run steps within ~10% of the longest run of the
    previous 30 days where the calendar allows. Some spikes can't be avoided: a race longer than any training run, or
    a long run right after a recovery week. Accept those knowingly, don't stack them (no other spike that week), and
    keep the days around them easy.
  - **No week more than ~25% above the last full week:** *rule of thumb.* The 10% weekly rule didn't reduce
    injuries in a trial (Buist et al. 2008); novices who added > 30% in two weeks had more distance-related injuries
    (Nielsen et al. 2014, not significant overall); week-to-week change showed no link in Frandsen et al. 2025.
  - **Every 4th week easier (deload):** *rule of thumb*, from coaching practice; no endurance trials.
  - **Taper:** volume −41–60% over ~2 weeks, keeping intensity and frequency. *Solid:* Bosquet et al. 2007
    (meta-analysis).
  - The 28-day load ratio (acute : chronic) is shown as context, not as an injury predictor: *contested*
    (Gabbett 2016; Impellizzeri et al. 2020).
- **Long runs are easy**, with a steady finish only in a few weeks. *Rule of thumb.*
- **Heavy, low-rep strength** (4–8 reps, reps in reserve) for running economy, without the size that high-rep sets
  bring; jumps (plyometrics) built up gradually. *Solid for running economy:* Balsalobre-Fernández et al. 2016 and
  Llanos-Lagos et al. 2024 (meta-analyses: heavy loads and plyometrics help, light loads and isometrics less);
  Blagrove et al. 2018 (systematic review: 2–3 sessions a week); Rønnestad & Mujika 2014 (review). Little muscle
  gain and keeping it with one session a week: *indirect* (Rønnestad et al. 2010, cyclists, small groups). For
  injuries, see the next section.
- **Load balance** per phase: shares of 28-day load in low aerobic / high aerobic / anaerobic (`plan.json →
  load_targets`, docs/metrics.md → Load). *Rule of thumb*: the shape comes from the intensity research above,
  the exact percentages are this project's own (studies count time, this counts load). So a few points outside a target
  are worth saying but not acting on (`near_short` / `near_over`, `build/phases.py → MARGIN`), and a target can be changed for an athlete with a reason. In taper and
  recovery weeks the mix isn't judged: 28 days mostly show the training before. Look at the volume and, in a taper, at
  whether a little fast work stayed; in recovery, at whether the easy runs were easy.

## Injury-prevention strength for runners

What the evidence says, honestly: **strength training prevents injuries well in sports overall, but trials in
runners haven't shown it yet.**
- **Across sports:** strength training cut injuries to about a third (Lauersen et al. 2014 and 2018,
  meta-analyses), more with more volume. Stretching didn't prevent injuries (Lauersen et al. 2014; Yeung et al.
  2011, Cochrane, in runners).
- **In runners:** a meta-analysis of exercise programmes found no overall reduction in running injuries, with a
  hint that supervised programmes work (Wu et al. 2024, 9 mostly low-quality studies). A short unsupervised home
  programme (10' three times a week) didn't prevent injuries in first-time marathoners (Toresdahl et al. 2020).

So the case for a runner's strength work rests on four things:
- its proven benefit for running economy (above);
- the strong evidence from other sports;
- treatment evidence for the injuries runners get most;
- doing it **properly**: heavy enough, at least twice a week, consistently, ideally supervised at first. A token
  10-minute routine is what failed.

Recommend from this table, by the athlete's history (old injuries first), their other sports and their terrain.
Name the evidence level when recommending.

| Area | Exercises | Dose | Evidence |
|---|---|---|---|
| Calf and Achilles | heavy calf raises, straight knee and bent knee (the bent knee loads the soleus) | 3 × 6–15, slow (~3" up, 3" down), add load as it gets easy | *indirect:* heavy slow resistance and eccentric heel drops treat Achilles tendinopathy equally well (Beyer et al. 2015); no prevention trial yet |
| Knee (patellofemoral pain, the most common runner's complaint) | hip work (side-lying hip abduction, side plank, banded walks) **and** knee work (squats, split squats, step-ups) | 3 × 8–15, 2–3 times a week (typical in the treatment trials) | *indirect:* hip + knee exercise is the first-line treatment (Crossley et al. 2016; Collins et al. 2018, consensus); novices with strong eccentric hip abduction got less of it (Ramskov et al. 2015, cohort) |
| Hamstrings | Nordic hamstring curls | start low (2 × 5) and build over several weeks to 2–3 × 8–12; then 1–2 sessions a week keep it | *solid in team sports:* about half the hamstring injuries (van Dyk et al. 2019, meta-analysis, mostly football); not tested in distance runners. Most relevant for fast running and team sports |
| Groin | Copenhagen adduction (side plank, top leg on a bench) | as in the trial: 3 levels (short lever → long lever), 1 set of 3–15 per side, 3 times a week while building, then once a week | *solid in football:* 41% fewer groin problems (Harøy et al. 2019, cluster-randomised trial). For athletes with team sports or a groin history |
| Ankle | balance training (single-leg stance, eyes closed, unstable surface) | 3 times a week for 8 weeks after the sprain (the trial's home programme) | *solid after a sprain:* about a third fewer repeat sprains (Hupperets et al. 2009, randomised trial). For a past sprain or trail running |
| Tendons and running economy | plyometrics (pogo jumps, skipping, bounding, drop jumps later) | low volume, build up over weeks; never with tendon pain above the pain rule | *solid for economy* (Spurrs et al. 2003; Saunders et al. 2006; Llanos-Lagos et al. 2024); no injury-prevention trial |

**How the coach uses it:**
- **First plan (or no strength work yet):** ask first whether they want it (next section → The questions). If yes,
  pick from the table by the athlete's history, other sports and terrain. For a runner who only wants this, two short
  sessions a week in the leg programme (`plan.json → leg_routines`); for one who also lifts for other reasons, these
  exercises go into the lower-body part of the strength plan instead of extra sessions. Set the leg work next to the
  quality days (Principles).
- **Pain at a review:** besides the pain rule, check whether that area is covered. If it isn't, suggest the matching
  exercise from the table. A pain that keeps coming back, or anything beyond the rule, goes to a physio, and their
  advice wins.
- **Progression and adherence matter more than the exact choice of exercise.** Check at each strength review that
  the sessions are actually being done (`skills/sports-strength-review`).

## Strength plans: the whole body, by the athlete's priorities

Leg work for runners (above) is one reason to lift; most people who lift have others. A strength plan starts from
what the athlete wants out of the gym, covers the whole body unless they ask for less, and fits around the running.

**The questions** (`sports-plan` asks them when building a plan, skipping what the athlete file already says):
1. **Priorities, ranked:** injury-proofing for running · general strength · muscle / looks · health / longevity.
   Default with a running plan: injury-proofing, then health; without one: health.
2. **Days and equipment:** how many gym days, which ones, and where (gym, home with some weights, bodyweight only).
3. **With a running plan only:** "Do you want leg work to protect you from running injuries?" Default yes. Yes →
   the table above, inside the plan's leg work (not extra sessions); no → the lower body is trained for the other
   priorities only, still under the running rules below.

**The dose by priority.** The top priority sets the rep range and effort; the others add exercises, not sessions.

| Priority | Sets per muscle a week | Reps · effort | Sessions | Evidence |
|---|---|---|---|---|
| Injury-proofing for running | as in the table above | heavy, slow; 4–8 reps for economy | 2 a week with legs | see the section above |
| General strength | ~4–10 hard sets of the main lifts; more helps less and less | 3–8 reps at ~2–3 reps in reserve; heavier as it gets easy | 2–3 per muscle | *solid:* heavier loads give more strength than light ones (Lopez et al. 2021, network meta-analysis); strength rises with volume with diminishing returns, and frequency helps strength a little (Pelland et al. 2026, meta-regressions); stopping well short of failure costs no strength (Robinson et al. 2024, meta-regressions). Progression model: ACSM 2009 (position stand) |
| Muscle / looks | ~10+ hard sets, more for lagging muscles | 6–15 reps (any load from ~6 to ~30 reps works if close to failure), 0–2 reps in reserve | 2 per muscle | *solid:* ≥ 10 sets a week grew more than fewer (Schoenfeld et al. 2017, meta-analysis); growth is similar across loads when sets are hard (Lopez et al. 2021); closer to failure grows more (Robinson et al. 2024; failure itself adds little: Refalo et al. 2023) |
| Health / longevity | ≥ 4 hard sets, every major group | 6–15 reps, 1–3 reps in reserve | 2 a week, 30–60' in all | *solid for the guideline:* all major muscle groups on 2+ days a week (WHO 2020, Bull et al.); 30–60' a week of muscle-strengthening was linked to 10–17% lower mortality, with no clear extra benefit beyond (Momma et al. 2022, meta-analysis of cohorts, *observational*). Bone: heavy, low-rep lifting raised bone density in women with low bone mass (Watson et al. 2018, LIFTMOR, randomised trial) |

- **Frequency is a way to fit the volume, not a goal:** with the same weekly sets, training a muscle 1, 2 or 3 times
  a week grows it about the same (Schoenfeld et al. 2019, meta-analysis), and a time-efficient plan reaches enough
  weekly sets with multi-joint lifts (Iversen et al. 2021, narrative review). Twice a week per muscle is the default:
  it keeps each session short and meets the health guideline. *Solid.*
- **Running alongside doesn't cost much muscle or maximal strength:** concurrent training didn't blunt hypertrophy or
  maximal strength, but did blunt explosive strength, mostly when both were in the same session (Schumann et al.
  2022, meta-analysis of 43 studies; Wilson et al. 2012 found more interference, especially with running). *Mixed,
  leaning solid.* So the upper body needs no special care; leg work follows the running rules (Principles → Hard days
  hard: quality day, 6 h+ after the run, 48 h+ before the long run), and race and taper weeks cut it (`leg_rx`).
- **Muscle first and a running plan:** say plainly what it costs: the leg sessions stay near the runner dose
  (heavy, low reps, reps in reserve), so the legs grow less than the upper body, and a big leg session on a quality
  day adds fatigue. Upper-body volume is free to follow the hypertrophy row. *Indirect*, from the rows above.

**The week, by days available** (*rule of thumb*: every layout gives each muscle ~2 sessions a week):

| Gym days | Layout | With a running plan |
|---|---|---|
| not said | 2 × full body | full body A on the quality day (PM), B 2–3 days later, 48 h+ before the long run |
| 1 | 1 × full body; say it's below the 2-day minimum | on the quality day |
| 2 | 2 × full body (A / B: different exercises per pattern) | as for "not said" |
| 3 | lower / upper / full body | lower on the quality day, full body's legs light |
| 4 | upper / lower / upper / lower | the two lower days: the quality day and one 48 h+ before the long run; never the day before the long run |

**Building the routines:** one exercise per movement pattern, with swaps for their equipment: squat (or leg press),
hinge (Romanian deadlift, hip thrust), single-leg (split squat, step-up), calves, horizontal and vertical push,
horizontal and vertical pull, core; then the runner table's extras if they said yes. Pull at least matches push
(`BALANCE_REF`, docs/metrics.md → Strength). Each routine gets a `legs` tag (heavy / light / none) so the running
rules and the weekly check know which sessions load the legs. New lifters start at the low end of the sets, with
technique first; the strength review raises the dose from their log.

## Adjustment rules

- **Pain:** up to 3/10 while running is OK if it's gone by the next morning. More than that, or still there the next
  morning: replace the next run with rest or cross-training and skip quality until it's gone. Two weeks in a row: see
  a physio. *Indirect:* a more cautious version of the pain-monitoring model, under which Achilles patients kept
  running and jumping at up to 5/10 with no harm (Silbernagel et al. 2007, randomised trial); not tested as a
  prevention rule.
- **Pain: ask, log, follow up.** Niggles caught early are what keeps an athlete running, so the coach never waits
  to be told:
  - **Ask** at every review, even when the athlete says nothing about it: one short question (where, how bad 0–10,
    during or after running, gone by the next morning?).
  - **Invite** them to report it any day, not only at reviews: say so at setup and whenever pain comes up ("tell me
    as soon as something hurts, even a little: I'll log it and keep an eye on it").
  - **Log** every pain mentioned, in any conversation, the same day as an observation (below): where, 0–10, when it
    hurts, what was changed. Small ones too: a pattern across weeks is the point. A pain that keeps coming back is
    worth a daily score (`data/scores.json`, docs/data.md): agree with the athlete what to score (e.g. morning pain
    0–10), the limit and what happens at it; log each score they report, and offer the daily-score example plugin to
    chart it (docs/plugins.md → Examples).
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

## Sources

The research behind the principles above. The plan page shows this list under *Where this comes from*: keep one
line per topic, short citations (authors, year, journal).

- **Intensity distribution (~80% easy):** Seiler 2010 (Int J Sports Physiol Perform); Stöggl & Sperlich 2014 (Front Physiol); Rosenblat et al. 2019 (J Strength Cond Res, meta-analysis); Oliveira et al. 2024 (Sports Med, meta-analysis); Casado et al. 2022 (Int J Sports Physiol Perform, systematic review); Muniz-Pumares et al. 2025 (Sports Med, 119,452 marathon runners).
- **Progression and injury:** Frandsen et al. 2025 (Br J Sports Med: single-run spikes vs the longest run in 30 days); Nielsen et al. 2014 (J Orthop Sports Phys Ther, novice runners); Buist et al. 2008 (Am J Sports Med: the 10% rule didn't help).
- **Load ratios, contested:** Gabbett 2016 (Br J Sports Med); Impellizzeri et al. 2020 (Int J Sports Physiol Perform).
- **Strength training and running economy:** Balsalobre-Fernández et al. 2016 (J Strength Cond Res, meta-analysis); Blagrove et al. 2018 (Sports Med, systematic review); Llanos-Lagos et al. 2024 (Sports Med, meta-analysis); Beattie et al. 2014 (Sports Med, systematic review); Rønnestad & Mujika 2014 (Scand J Med Sci Sports, review).
- **Keeping strength with one session a week:** Rønnestad et al. 2010 (Eur J Appl Physiol, cyclists).
- **Plyometrics and running economy:** Spurrs et al. 2003 (Eur J Appl Physiol); Saunders et al. 2006 (J Strength Cond Res).
- **Strength training and injuries:** Lauersen et al. 2014 and 2018 (Br J Sports Med, meta-analyses: about a third of the injuries; stretching no effect); in runners: Wu et al. 2024 (Sports Med, meta-analysis: no clear effect, supervised maybe); Toresdahl et al. 2020 (Sports Health: a 10-minute home programme didn't help); Yeung et al. 2011 (Cochrane: stretching no effect in runners).
- **Specific injuries:** Nordic hamstring curls: van Dyk et al. 2019 (Br J Sports Med, meta-analysis); Copenhagen adduction: Harøy et al. 2019 (Br J Sports Med); balance training after an ankle sprain: Hupperets et al. 2009 (BMJ); Achilles loading: Beyer et al. 2015 (Am J Sports Med); patellofemoral pain: Crossley et al. 2016 and Collins et al. 2018 (Br J Sports Med, consensus); Ramskov et al. 2015 (J Orthop Sports Phys Ther).
- **Pain-monitoring model:** Silbernagel et al. 2007 (Am J Sports Med).
- **Concurrent training:** Wilson et al. 2012 (J Strength Cond Res, meta-analysis); Schumann et al. 2022 (Sports Med, meta-analysis: no cost to hypertrophy or maximal strength, some to explosive strength); Robineau et al. 2016 (J Strength Cond Res: 6 h+ between sessions).
- **Strength plan dose (volume, load, frequency, effort):** Schoenfeld et al. 2017 (J Sports Sci, meta-analysis: weekly sets and hypertrophy); Schoenfeld et al. 2019 (J Sports Sci, meta-analysis: frequency with equal volume); Lopez et al. 2021 (Med Sci Sports Exerc, network meta-analysis: load); Pelland et al. 2026 (Sports Med, meta-regressions: volume and frequency); Robinson et al. 2024 (Sports Med, meta-regressions: proximity to failure); Refalo et al. 2023 (Sports Med, meta-analysis: failure vs non-failure); Iversen et al. 2021 (Sports Med, narrative review: time-efficient programmes); ACSM 2009 (Med Sci Sports Exerc, position stand: progression models).
- **Strength for health:** Bull et al. 2020 (Br J Sports Med: WHO guidelines); Momma et al. 2022 (Br J Sports Med, meta-analysis of cohorts: 30–60' a week); Watson et al. 2018 (J Bone Miner Res: LIFTMOR, heavy lifting and bone density).
- **Reps in reserve:** Zourdos et al. 2016 (J Strength Cond Res); Helms et al. 2016 (Strength Cond J).
- **Tapering:** Bosquet et al. 2007 (Med Sci Sports Exerc, meta-analysis).
