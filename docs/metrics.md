# Metric definitions

How every number on the pages is computed. Constants named here live in `build/metrics.py` or in the page modules
under `build/pages/`; values that depend on the athlete come from `config.json` (see [config.md](config.md)).
The athlete's own notes (why a threshold was set where it is, what was tested, dated decisions) belong in the athlete
file, not here.

## Runs

- **Grid:** streams are resampled to 5 s; speed = Δdistance over a 30 s centred window; *moving* = speed > 1.2 m/s
  and no raw recording gap > 20 s.
- **Run type** (first match wins), from the run's name (`config.json → run_names`, regular expressions) and Strava's
  `Race` tag: `race` → `long` (≥ 75 min, or "long" in the name and ≥ 60 min; hard long runs stay long, intensity is
  covered by the zone charts) → `easy` → `intervals` → `tempo` → else `easy`. Then an `easy` run with at least 5 min of
  HR and **less than `easy_share` (default 80%) of its HR time at or below LT1** becomes `steady`, with **strides left
  out** (bursts of 10–60 s at ≥ 1.25× the run's median speed that lift HR ≥ 6 bpm within 60 s, plus 90 s of HR lag
  after each; skipped if the bursts add up to > 10% of moving time; `strides_s` = seconds left out; `stride_mask`). Hand overrides
  in `data/run_types.json` win and are left alone; runs without HR stay easy. **Names only, on purpose:** stream-based
  rep detection and speed-variability rules fire on hills, traffic lights and noisy GPS. Name runs descriptively
  (`Tempo 6km`, `300m Repeats`) and put real sessions with generic names in `run_types.json`. `speed_cv` (60 s speed
  coefficient of variation) is still computed and excludes interval-like runs from decoupling.
- **Zones (`zones`):** seconds of moving time per zone of `config.json → hr.zones`; `zones_strava` uses the optional
  comparison set (`hr.zones_compare`).
- **Steady pairs:** points after 8 min whose trailing 120 s is all moving with speed CV < 6% and |grade| < 3% (when
  altitude exists); pair = (mean speed of the last 60 s, HR). One every 15 s.
- **`hr_at_pace`:** median HR of steady pairs within ±4.5% of each reference pace (`config.json → ref_paces`;
  ≥ 8 pairs = 2 min), each pair's HR moved onto the reference pace along the pooled between-run slope (as `v150`).
  ±4.5% tiles 30 s pace steps, so no pace falls between windows. On HR-capped easy runs every slow pace reads near the
  cap: there, pace at the reference HR is the more useful number.
- **`v150` / pace at the reference HR** ("pace at 150 bpm" when `hr.ref` is 150; the field keeps the name `v150`
  whatever the value): how fast you run at a fixed, easy heart rate. Faster at the same HR = a better aerobic engine.
  It is a common way to follow aerobic fitness (the idea behind heart-rate tests such as Maffetone's MAF test, or the
  "efficiency factor" of speed per beat); the reference HR itself is a personal choice, not a research value:
  `config.json → hr.ref`, by default LT1 − 5 rounded down to a multiple of 5, so that easy runs give many steady
  minutes near it. Any value inside your easy range works; what matters is keeping it fixed, so the trend compares
  like with like. **How:** median speed of steady pairs with HR within ±15 bpm of the reference (`REF_BAND`), each
  shifted onto it along the **between-run** HR/speed slope (≈ 28–30 bpm per m/s, demeaned per year; `runs.json → hr_speed_slope`). The
  within-run slope is flattened by noise, so it isn't used. Plotted from `config.json → recent_from` (set it when
  older phone / optical HR is noisy). **Which runs:** easy, steady and long only (`V150_TYPES` in build/pages/common.py): in interval and tempo
  sessions the steady points are jogs right after hard reps, where HR is still high, so they read too slow. Under
  10 min of steady running near the reference HR a run's value is marked rough (≈, `v150_rough`).
  A run needs 3 min of it (`V150_NEED_MIN`) to get a value; without one, the tooltip on its "–" in reviews.html says why (`v150_why()`).
  **Estimates** (`v150_est`): a run without a value gets the median of its 5-min sections (`long_sections()`: no stop or
  stride, net grade ≤ 1.5%, mean HR within `REF_BAND`, at least 2), shifted the same way. Noisy GPS mostly averages out over
  5 min, but so does a really uneven run, so they appear only behind the *With estimates* switch on fitness.html, as hollow
  dots; never in "now", the weekly values or the models.
  **"Now"** (`v150_at()`): the plain median of the last 60 days' runs, at least 4 (`V150_MIN`); with only 3
  (`V150_ROUGH`) it is still shown, marked ≈. One run's value scatters ~±30 s/km, so week-to-week changes of a few
  seconds are noise. `data/v150_weekly.json` freezes the value at the end of each week once the data reaches the next
  Monday (delete an entry to recompute it): that is "pace at the reference HR now" everywhere (overview, Fitness, reviews).
  The overview line uses the same definition with one point per run and one on the data's last day, so it ends on "now" (`v150_trailing()`); the Fitness line is a
  centred 4-month rolling median (history without lag).
- **Pace at the reference HR, models:** `python3 build/v150_compare.py [--since DATE]` scores every model in its `MODELS` on
  the history: forecast error (each run vs the model's value the day before), weekly jump, distance to the hindsight
  line, and coverage. Switch models only when one beats the current one on forecast error without lagging or covering
  less. Per-point values for the pooled model are in `data/v150_pairs.json` (written by metrics.py).
- **Decoupling (drift):** steady runs (60 s speed CV ≤ 15%), measured after a 10-min warm-up; EF = mean speed / mean
  HR for each half; (EF1 − EF2) / EF1 · 100. Under 5% = within the aerobic base. Strides (+ 90 s HR lag) are left out
  on easy and long runs. Computed from 10 min measured; under 30 min `decoupling_rough: true` (shown with ≈, left out of
  the drift chart; `decoupling_min` = minutes measured). Each half's mean speed and HR are stored as `drift_halves` (the worked example on reviews.html).
- **Recovery between reps (`rep_hrr`):** watches don't export their post-run HR recovery, so `rep_recovery()` reads
  the recoveries *inside* interval and tempo sessions that have the watch's laps: a rep = a lap ≥ 30 s followed by a
  lap ≥ 55 s at least 1.3× slower (`REP_JOG_*`); peak = highest HR from 15 s before to 20 s after the rep's end;
  drop = peak − HR 60 s after the end (`HRR_S`); the jog pace over that minute is kept with it. Main set = reps of the
  same time or distance (± 10%) with the most time; `drop` = its median, `fade` = last rep's drop − the others' median,
  `fade_jog` = its jog pace − theirs. A faster last jog lowers the drop on its own, so a fade is only called when the
  last jog wasn't ≥ 20 s/km faster (`REP_HRR_FADE`, `REP_HRR_JOG_FAST`). Compare sessions of the same kind only:
  short reps (≤ 400 m), 1 km–mile reps and threshold reps (3'+) (`rep_kind()`). A main set needs 2+ reps. **Laps**
  (`lap_file()`): the watch's FIT download (`fit/`), else any FIT in `$SPORTS_CACHE_DIR/fit_laps/` (matched by start
  time ± 2 min), else the Strava export FIT. Sessions that can't be read go in `data/fixes.json → rep_hrr_skip` with
  the reason. Recoveries slower than 20:00/km show as walk/stand. The laps of every quality run are stored as
  `runs.json → laps` (`watch_laps()`), also used by the weekly score.
- **Best efforts:** fastest elapsed time over 1 km / 5 km / 10 km / half / marathon anywhere inside a run.
- **Riegel exponent:** t₂ = t₁ · (d₂/d₁)^k, k fitted from the best efforts. Well-trained runners sit near k ≈ 1.06.
- **HR residual (recovery page):** steady-segment HR minus the regression of HR on speed over the last season; +
  means the run cost more than usual.

## Load

- **Spikes** (`run_spikes()` / `planned_spikes()` in build/pages/weeks.py): a run more than 10% longer than the longest
  run of the previous 30 days (`SPIKE_OVER`, `SPIKE_DAYS`; days before the run's own day; no earlier run in the window
  → not judged). Planned runs still to come are judged the same way against the runs done and the planned runs before
  them, so the plan itself is checked. Source: Frandsen et al. 2025 (Br J Sports Med; 5,205 runners, GPS-watch data,
  observational): > 10–30% longer ~1.6× the injury rate, > 30–100% ~1.5×, > 100% ~2.3×; week-to-week change showed no
  link. Shown as a note on the overview's weeks and the run's details, a `+N% vs 30 d` pill on planned runs on
  plan.html, and in `data/load.json → spikes` for the run review. Races count like any run (a marathon is a spike by
  nature: the point is to see it and plan around it).
- **Load and load balance:** Banister TRIMP over every 5 s point with HR (recording gaps excluded), HR reserve from
  `hr.rest` to `hr.max`. Each point goes to a bucket: **low aerobic** HR ≤ LT1; **high aerobic** LT1–LTHR;
  **anaerobic** if the 30 s speed ≥ 1.03 × threshold speed (`threshold_pace_s_per_km`; scored at max HR because HR
  lags behind short repeats) **or** HR ≥ LTHR unless the pace is slower than 0.90 × threshold speed (then it's cardiac
  drift on a slow or hot run and stays high aerobic). Sports without usable speed (team sports) use the HR rules only.
  With the watch's own loads (COROS training effect snapshots) the totals are shown in watch units (× the median
  watch / TRIMP ratio over matched activities, at least 5), else in TRIMP. Targets are **shares of 28-day load** per
  plan phase (`plan.json → load_targets`; without them, those of the standard phase it's `like`, else the base phase's,
  and the page says so: build/phases.py). A share is flagged short or over only beyond a margin (`MARGIN`: 5 points, 3 for
  anaerobic; the bars say "low" / "high"), since the targets are a rule of thumb and an LT1 a few bpm
  off moves the shares about as much. Within the margin the status is `near_short` / `near_over`: the verdict says
  "close to target", the bar says "close" and draws the margin on that side, the dot stays green and there's no advice. The weekly score has no margin: it takes points off
  gradually from the target's edge. In a week labelled
  `taper` or `recovery`, and the race week that ends a taper, the mix is shown but gets no verdict, and the weekly score
  leaves it out (build/phases.py → `UNJUDGED_WEEKS`): the week lasts 7 days and the mix 28. A run without HR has no load (missing, not 0) and isn't counted; with none in
  the last 28 days there's no verdict. Load weighs hard minutes
  ~2× easy ones, so 80% of *time* easy ≈ 65% of *load*. The watch's own anaerobic training effect also rises on long
  hard runs, and the pace rule misses hill repeats, so the bucket split agrees with the watch less than the total.
  Data from phone / optical HR and noisy GPS gives odd mixes, so the long views start at `config.json → recent_from`.
- **Minutes played** (team sports in `config.json → sports.load` with a `play_hr`): recorded 5 s points whose 30 s
  median HR is ≥ `play_hr`; bench dips shorter than `play_min_s` count as play and play bursts shorter than it (warm-up)
  don't. Recording pauses are never play. HR falls more slowly than it rises, so it reads ~½' high per shift. Record
  the whole match without pausing: the bench recovery is part of the load, and the HR already tells play from bench.
  `played_mask()` → `play_spans()` gives the on-court spans for the match chart.

## Strength (Hevy)

- **Working sets:** every non-warm-up set with reps or a duration.
- **Pattern** from the exercise name (`PATTERNS` in metrics.py, first match wins: jumps, calves, single-leg, leg
  machines, hinge, squat, vertical / horizontal push and pull, core, delts, biceps, triceps), grouped into **regions**
  legs / push / pull / core (face pulls and rear-delt flyes count as pull). Exercises matching nothing are region
  *other*.
- **Focus** (`session_focus`): when the routine name names exactly one area (`FOCUS_BY_NAME`: chest/push → push,
  back/pull → pull, leg(s), shoulder(s), abs → core; abs next to another area is ignored), the name decides; two or
  more areas → **mixed**, unless one region has ≥ 80% of the sets (`FOCUS_OVERRIDE`). Otherwise by sets: **core** when
  ≥ 50% of the classified sets are core; else, with core and cardio left out (`FOCUS_ACCESSORY`), **shoulders** when
  ≥ 50% have Hevy primary muscle *shoulders*, else the region with ≥ 50% (an exact tie is mixed), else mixed.
  `focus_share` = the focus area's share of those sets; the session log marks a named day under 50% with ⚠.
- **Leg session** (`is_leg_session`, what ticks off the plan's leg days): ≥ 50% of the working sets on leg muscles,
  or the title names legs and there are ≥ 6 leg sets (`LEG_MIN_SETS`; a light leg day is about 6). It counts for
  its own day first; a spare one makes up for another day of the week (`legs_elsewhere`). **Mixed sessions say their parts**
  (`mixed_parts`): the areas in the title, else the regions with ≥ 15% of the sets.
- **HR:** the watch's strength recording overlapping the Hevy workout by ≥ 50% of the shorter span, or starting
  within 20 min. Hevy wins for exercises and weights.
- **Posterior : quads** = hamstring + glute + lower-back sets / quad sets, by Hevy's primary muscle.
- **Watch sets** (`watch_detail()`): COROS strength FIT files have a `set` message per work set and per rest (start,
  duration, reps, weight). They're paired with Hevy's sets in order when the counts match (or match with warm-ups);
  otherwise `align_sets()` aligns the two lists like a diff on reps and weight, accepted when ≥ 60% of the sets match
  well. A Hevy set with no watch set gets its timing from the biggest HR rise (≥ `SPIKE_MIN` = 20 bpm) in the rest
  where it belongs, marked inferred; without a clear rise it stays untimed. A watch set with no Hevy set is listed as
  *probably missing in Hevy*. Per set: seconds, rest until the next set (pauses > 10' are breaks, left out of rest
  stats), peak HR in the set + 20 s, HR drop 60 s into the rest. Per session: work time, median rest, max HR, TRIMP
  load with the HR rules.
- **e1RM** = weight × (1 + reps / 30) (Epley), sets ≤ 12 reps; Hevy logs dumbbells as the **total of both**. Main lifts
  are grouped Legs / Push / Pull / Shoulders (`LIFT_GROUPS`), movements done in the last 8 weeks first. Pull-ups count
  `body_weight_kg` + any added weight.
- **Breaks** (strength page, 21+ days): a short return doesn't end a break: two breaks are one when the return between
  them lasted ≤ 7 days or ≤ 2 sessions (`BREAK_RETURN_DAYS`, `BREAK_RETURN_N`), and a short return followed by 14+
  more days off (`BREAK_TAIL`) stays in the break too. Running breaks on history.html are not merged.
- **Balance** (`BALANCE_REF`): pull : push ≥ 1, posterior : quads ≥ 1, single-leg ≥ ⅓ of knee/hip sets, calves ≥ 3
  and legs ≥ 12 sets a week.

## Other sports

- **Climbing attempts** (`climb_attempts()`): HR on a 1 s grid, running median ± 5 s; an attempt = a rise of
  ≥ `ATTEMPT_RISE` (15 bpm) from the last low, its peak counted once HR falls 8 bpm from it, peaks < 45 s apart merged.
  For the session chart it keeps `hr10` (smoothed HR every 10 s) and `spans` ([rise start, peak] per attempt; the rise
  starts where HR last sat within `ATTEMPT_START` = 3 bpm of the low). Whole-session average HR (mostly rest) is what
  counts for load; the median peak says how hard the attempts were. HR shows only part of climbing's cost.
- **Day logs:** sports whose session days come from an app (`config.json → sports.day_logs`) appear as sessions
  without minutes or HR on days with no watch recording of that sport.

## Races and trail

- **No hills (run.html, road races):** a km's time divided by what its gradient does to the pace. From the event's own figures
  (`races.json → goals[].course.grade`), else from the recording: altitude averaged over ±50 m every 100 m, each 100 m costing
  3.27·g + 0.133·g² % at a gradient of g % (`grade_cost()`, our fit to Strava's grade-adjusted pace: about −6% at −2%, +11% at +3%;
  g kept within −9 and 15), averaged per km. Left out when the altitude is GPS noise (`ROUGH_ALT`) or no km changes by `GRADE_SHOWN` %.
  The shaded climb is the stretch that gains the most over a 2% grade, from `CLIMB_M` metres up.
- **Ahead or behind (run.html):** running total of the plan's (or the edition before's) kms minus this race's. A recording more than
  `OFFICIAL_GAP_S` s from its official time has its kms scaled to it. An incomplete race uses the watch's own kms and is compared
  up to the last km mark within `SAME_COURSE_M` of the other edition's, so a shortcut doesn't count (the edition table has the gap there).
- **Race rating (0–100):** how a goal race (`races.json → goals`, matched by date) went against its own plan, computed
  by `race_rating()` in build/pages/races.py, never typed. **Result 50**: finish (official time, else elapsed) inside
  or faster than the target's time range (parsed from `goals[].target`, e.g. "43:00–43:25 (B)", h:mm for ≥ 21 km) =
  full, 0 at 4% slower (`RESULT_ZERO`). **Execution 30**: the HR cap in the target or the plan's race session and, with
  a per-km plan (`goals[].splits`, the column named in the target), each km within ± 5 s (0 at 20 s faster / 30 s
  slower, faster free in the last `SPLIT_FREE` km) times its km's HR-cap factor; a km in `splits.allowance` (time for the crowd…) run faster than
  planned costs nothing, HR cap included. Its km are the GPS distance scaled to the official one (`official_kms()`). **Pacing 20**: road races without a
  per-km plan only, second half vs first, 0 at 5% slower (`FADE_ZERO`). Parts that can't be measured count for nothing
  and the others share the 100 points. **Controlled races** ("controlled" in the target): execution 60 + result 40
  (`RATE_CONTROLLED`), the result against a time **computed from earlier data only** (`controlled_estimate()`):
  planned effort-km (`goals[].distance_km` + `goals[].gain_m` / 100) ÷ the median effort-km/h at HR 170 of the trail
  races in the 2 years before, shifted to the HR cap − 5, ± 5% (`EST_YEARS`, `CTRL_MARGIN`, `EST_TOL`). Races without
  a goal entry have no rating.
- **Climb VAM** (`climb_vam`): metres gained per hour on the climbing stretches only (200 m stretches rising ≥ 4%,
  moving time inside them; `climb_m`, `climb_s`), from the stream's altitude (a flat altitude line counts as none).
  It rises with steepness, so read it next to m/km; races.html plots it against the course's m/km with a
  least-squares trend (`climb_trend()`). **GAP** is Strava's (from the bulk export only).
- **Trail effort-km/h:** (km + gain/100) / moving hours, i.e. 100 m of climbing counts as 1 km (`TRAIL_CLIMB_M`).
  **At HR 170:** shifted to 170 bpm along the between-run HR/speed slope, so races run harder or easier compare
  (`trail_efforts()`). Hilly training runs (easy/steady/long, ≥ 25 m/km, ≥ 3 km: `HILL_M_PER_KM`, `HILL_MIN_KM`) add
  points; they read higher and noisier. Trail races carry `effort` (race / controlled / easy) in races.json. A personal
  climb factor can be fitted with `build/climb_fit.py` once enough hilly runs with altitude exist. These measures stay
  metric whatever `units` says.

## Recovery (HRV, resting HR, sleep)

- **Days** are dated by the wake-up day. Sources: the COROS MCP (`coros` snapshots) or any other (`wellness`
  snapshots, e.g. intervals.icu); see [integrations.md](integrations.md).
- **HRV baseline and normal range:** COROS gives its own. For any other source the build computes them from the
  athlete's nights (`fill_hrv_range()` in build/pages/common.py): baseline = mean of the last 28 nights, normal range =
  baseline ± 1 standard deviation of those nights, from the 14th night on. That is how COROS's own values behave:
  on six months of a COROS watch's nights the formula lands within ~0.6 ms of COROS's baseline and range on average.
  RMSSD and SDNN nights (`hrv_kind`) never share a window. HRV from different devices can't be compared, so every
  rule reads HRV only against this personal range.
- **Readiness** (overview dots and tile; `readiness_day` in build/pages/overview.py): red = HRV below range today and
  yesterday, or resting HR 5+ bpm over the previous 7 days' mean; amber = HRV below range today, **or its 7-day average
  below today's range** (at least 3 nights in the 7 days), resting HR 3+ over, or a night under `short_night_h`. A low
  night followed by a recovered one is not amber by itself. Before a range exists, HRV doesn't count.
  **Why these HRV rules** (the evidence, so later changes can be weighed against it):
  - *Two low nights for red.* The first HRV-guided training study (Kiviniemi et al. 2007, *Eur J Appl Physiol*
    101:743–751, [PubMed 17849143](https://pubmed.ncbi.nlm.nih.gov/17849143/)) made the day easy or a rest day when
    morning HRV fell below the athlete's reference (10-day mean − 1 SD) **or fell for two days running**; when HRV rose or
    held, the day was hard. A morning that bounces back from a low night is a hard day under that rule.
  - *The 7-day average for amber.* A single morning's HRV is noisy. Plews et al. (2012, *Eur J Appl Physiol*,
    [PubMed 22367011](https://pubmed.ncbi.nlm.nih.gov/22367011/); 2013) found a **7-day rolling average** tracked
    adaptation better than any single day, with at least 3 valid nights a week. Vesterinen et al. (2016, *Med Sci Sports
    Exerc* 48:1347–1354, [PubMed 26909534](https://pubmed.ncbi.nlm.nih.gov/26909534/)) used that average to time the
    hard sessions of 40 recreational runners (hard only while it stayed in the athlete's normal band): fewer hard
    sessions, and their 3000 m improved (2.1%) while the fixed-plan group's didn't significantly. The Australian
    Institute of Sport's HRV guide recommends the same ([PDF](https://www.ais.gov.au/__data/assets/pdf_file/0013/1130260/HRV-BPG_FINAL.pdf)).
    These studies used RMSSD measured on waking; a watch's nightly average is a close cousin, not the same measure, and
    here the band is the watch's own normal range rather than a smallest worthwhile change.
  - *Why the rule changed (2026-12-17).* Until then amber also fired the morning **after** a single low night, even
    when that morning was back in range. On one athlete's 190 nights with a range (26 below it), a single low night
    followed by a normal one happened 13 times, and the next night was low again only once: a recovered morning
    almost always means the dip is over. The yesterday-only amber was dropped; the 7-day average now catches the slow
    slides that single nights miss.
- **Training load ratio** (tile): short / long load as the source reports it (COROS's acute and chronic load,
  intervals.icu's ATL / CTL); left out when the source has none.

## Weekly score (0–100, reviews.html)

How well a week executed the plan, computed from the data (`week_score` in build/pages/reviews.py), never typed.
Readiness (HRV, resting HR, sleep) is left out on purpose: it's how the body reacted, not what was done.

- **Easy discipline 40:** easy and long runs, each 80%+ of the time ≤ LT1 = full, 60% = 0 (`EASY_ZERO`), weighted by time.
- **Intensity 25:** the week's *running* load against the phase band, scored once the week is complete: low aerobic
  below the band and anaerobic above it always cost points, high aerobic below it only in the phases built around
  threshold work (10K and half, or `like` them: `MIX_CHECKS`, build/phases.py → `THRESHOLD_FOCUS`); `MIX_ZERO` points outside = 0; load sports don't count here. In a week with a
  quality session, how its reps were run is a third check (`quality_execution()`): the main set is the first `N×M'` /
  `N×X km` in the session text; the reps are the watch's laps of that length (`lap_reps()`: within 3%, `LAP_TOL`),
  else the N fastest stretches of that length in the run's `rep_trace` (`trace_reps()`); each rep is full marks inside
  the prescribed pace range (a single pace = ± `QUAL_TOL` s/km), 0 at `QUAL_FAST_ZERO` s/km faster or `QUAL_SLOW_ZERO`
  slower, times 1 − its share of time above the session's `HR ≤ N` cap / 50%. A **race whose plan session has an HR
  cap** ("HR ≤ 172 on climbs") is checked the same way (`race_execution()`; "on climbs" = `CLIMB_SEG` m stretches
  rising ≥ `CLIMB_GRADE`).
- **Plan 35:** each planned session that is due, matched to a run (long ↔ longest run, the rest in date order),
  scored against its own prescription in minutes ("+ N strides" adds `STRIDE_S` = 80 s each) or km when written in km:
  full from 90% to 115% (`PLAN_FULL`), 0 at 50% or 160% (`PLAN_ZERO`); the long run counts double; quality, race and
  load-sport sessions = done or not. Runs left over are **unplanned** and add to the week's running time: above 120%
  of the planned running time (`TIME_CAP`) the plan part shrinks, to 0 at 200% (`TIME_ZERO`). Planned load-sport
  sessions count as done or not; unplanned ones are only noted. Weeks with an `illness` / `pain` observation get full
  plan marks.

A review's score is the mean of its weeks. The explanation at the end of reviews.html is built from these constants.
