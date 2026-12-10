"""Make the demo athlete: a year of synthetic runs, watch health data, a plan, a review and races, ending today.

    python3 demo/make_demo.py            # writes demo/data/, demo/strava-export/, demo/.cache/, demo/samples/ and
                                         # demo/strength-files/ (ignored by git)
    SPORTS_ROOT=demo python3 build/refresh.py

Nothing here is real: the runner, the places and every number are invented, with a fitness that improves over the
year (pace at 150 bpm from ~6:45 to ~6:05 per km). Deterministic for a given day (seeded).
"""

import gzip
import json
import math
import random
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TODAY = date.today()
START = TODAY - timedelta(weeks=52)
rnd = random.Random(TODAY.toordinal())

LT1, LTHR, HR_MAX, HR_REST = 150, 172, 190, 52
SLOPE = 29.0  # bpm per m/s


def v150_on(d):
    """The athlete's speed at 150 bpm (m/s) on day d: improves through the year."""
    f = (d - START).days / 365
    return 1000 / (405 - 40 * f)  # 6:45 → 6:05 per km


def hr_for(v, d, drift=0.0):
    return 150 + SLOPE * (v - v150_on(d)) + drift


def stream(d, segments, hilly=False):
    """segments: [(seconds, speed m/s)] → a 1 s stream {t, d, hr, alt} with HR lag, drift and noise."""
    t, dist, hrs, alt = [], [], [], []
    x, h, s = 0.0, 95.0, 0
    total = sum(n for n, _ in segments)
    for n, v in segments:
        for _ in range(n):
            drift = 6.0 * s / max(total, 1) if total > 2400 else 2.0 * s / max(total, 1)
            target = max(HR_REST + 40, hr_for(v, d, drift) + rnd.gauss(0, 1.2))
            h += (target - h) / (12 if target > h else 25)
            vv = max(0.0, v * (1 + rnd.gauss(0, 0.02)))
            x += vv
            t.append(s)
            dist.append(round(x, 1))
            hrs.append(round(h))
            alt.append(round(100 + (25 * math.sin(x / 900) if hilly else 3 * math.sin(x / 2000)), 1))
            s += 1
    return {"start": None, "t": t, "d": dist, "hr": hrs, "alt": alt, "source": "demo"}


def pace(sec_per_km):
    return 1000 / sec_per_km


RECENT = TODAY - timedelta(days=14)  # the last two weeks' runs come in through intervals.icu (saved answers), not Strava
SAMPLE = HERE / "samples" / "intervals"  # config.json → saved_answers: the demo pulls them with the real connector


def gpx(st: dict, start: datetime) -> str:
    """A run's GPX file (time, a straight track north as long as the run, elevation, heart rate), as watch apps write."""
    pts = []
    for t, d, hr, alt in zip(st["t"], st["d"], st["hr"], st["alt"]):
        when = datetime.fromtimestamp(start.timestamp() + t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        ext = f"<extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>{round(hr)}</gpxtpx:hr></gpxtpx:TrackPointExtension></extensions>" if hr else ""
        pts.append(f'<trkpt lat="{51.5 + d / 111320:.7f}" lon="-0.1000000"><ele>{alt}</ele><time>{when}</time>{ext}</trkpt>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="pacecraft demo" '
            'xmlns="http://www.topografix.com/GPX/1/1" xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">'
            f'<trk><type>running</type><trkseg>{"".join(pts)}</trkseg></trk></gpx>\n')


def session(kind, d, week_i):
    """(name, segments, tags, hilly) for one run."""
    e = pace(60 * 6.75 - 25 * (d - START).days / 365)  # easy pace speeds up with fitness
    if kind == "easy":
        mins = rnd.choice([35, 40, 45, 50])
        too_fast = rnd.random() < 0.25  # a quarter of the easy runs drift into steady
        v = e * (1.08 if too_fast else 1.0)
        strides = rnd.random() < 0.4
        seg = [(mins * 60, v)] + ([(20, e * 1.6), (60, e * 0.8)] * 6 if strides else [])
        return (f"🏃 Easy {mins}'" + (" + strides" if strides else ""), seg, [], False)
    if kind == "long":
        km = min(10 + week_i * 0.2, 21)
        mins = int(km * 1000 / e / 60)
        return (f"🏃 Long run {km:.0f} km", [(mins * 60, e * 0.98)], [], rnd.random() < 0.3)
    if kind == "intervals":
        reps = rnd.choice([5, 6])
        rep_v = pace(285 - 15 * (d - START).days / 365)
        seg = [(900, e)] + [(int(800 / rep_v), rep_v), (90, e * 0.75)] * reps + [(600, e)]
        return (f"🏃 {reps}x800m", seg, ["Workout"], False)
    if kind == "tempo":
        tv = pace(300 - 12 * (d - START).days / 365)
        seg = [(900, e), (int(5000 / tv), tv), (600, e)]
        return ("🏃 Tempo 5km", seg, ["Workout"], False)
    raise ValueError(kind)


RACES = [(TODAY - timedelta(weeks=40), 10, "Riverside 10K", 52 * 60 + 40), (TODAY - timedelta(weeks=24), 21.1, "Harbour Half", 1 * 3600 + 58 * 60),
         (TODAY - timedelta(weeks=9), 10, "Autumn 10K", 49 * 60 + 55)]
GOAL = TODAY + timedelta(weeks=5) + timedelta(days=(6 - TODAY.weekday()))


def main():
    for sub in ("data", "strava-export", ".cache", "samples", "strength-files"):
        shutil.rmtree(HERE / sub, ignore_errors=True)
    (HERE / "data" / "snapshots").mkdir(parents=True)
    (HERE / "strava-export").mkdir()
    (HERE / ".cache" / "streams").mkdir(parents=True)
    (SAMPLE / "files").mkdir(parents=True)
    acts = []  # intervals.icu's answer for the last two weeks

    # an empty bulk export: every run comes in through a Strava snapshot, as a new user's recent runs do
    with open(HERE / "strava-export" / "activities.csv", "w") as fh:
        fh.write("Activity ID,Activity Date,Activity Name,Activity Type,Elapsed Time,Distance,Moving Time,Elevation Gain,"
                 "Average Heart Rate,Max Heart Rate,Average Grade Adjusted Pace,Relative Effort,Filename,Activity Gear\n")
    (HERE / "strava-export" / "activities").mkdir()  # the unzipped archive's folder of activity files (empty here)

    runs, rid = [], 9_000_000_000_000
    week_days = {0: None, 1: "quality", 2: None, 3: "easy", 4: None, 5: "easy", 6: "long"}
    d = START
    while d < TODAY:
        week_i = (d - START).days // 7
        kind = week_days[d.weekday()]
        race = next((r for r in RACES if r[0] == d), None)
        skip = rnd.random() < 0.08 or (week_i % 4 == 3 and kind == "easy" and d.weekday() == 5)
        if race:
            km, name, secs = race[1], race[2], race[3]
            v = km * 1000 * 1.004 / secs  # GPS reads a little long, as on real race tracks
            clock = f"{secs // 3600}:{secs % 3600 // 60:02d}:{secs % 60:02d}" if secs >= 3600 else f"{secs // 60}:{secs % 60:02d}"
            name = f"{km:g}K {name} {clock}"
            seg, tags, hilly = [(secs, v)], ["Race"], False
        elif kind and not skip:
            if kind == "quality":
                kind = "intervals" if week_i % 2 else "tempo"
            name, seg, tags, hilly = session(kind, d, week_i)
        else:
            d += timedelta(days=1)
            continue
        rid += rnd.randint(1000, 90000)
        hour = 7 if d.weekday() < 5 else 9
        start = datetime(d.year, d.month, d.day, hour, rnd.randint(0, 50), tzinfo=timezone.utc)
        st = stream(d, seg, hilly)
        st["start"] = int(start.timestamp())
        gain = sum(max(0, b - a) for a, b in zip(st["alt"], st["alt"][1:]))
        if d >= RECENT and not race:  # through intervals.icu: a GPX file and its summary, as its API gives them
            (SAMPLE / "files" / f"i{rid}.gpx").write_text(gpx(st, start))
            acts.append({"id": f"i{rid}", "start_date_local": (start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S"),
                         "type": "Run", "name": name, "distance": st["d"][-1], "moving_time": len(st["t"]),
                         "elapsed_time": len(st["t"]) + 30, "total_elevation_gain": round(gain, 1), "source": "GARMIN_CONNECT",
                         "race": False, "gear": {"id": "g2", "name": "Red trainers", "distance": 380000}})
            d += timedelta(days=1)
            continue
        with gzip.open(HERE / ".cache" / "streams" / f"{rid}.json.gz", "wt") as fh:
            json.dump(st, fh)
        runs.append({"id": str(rid), "name": name, "start_local": (start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S"),
                     "distance": st["d"][-1], "moving_time": len(st["t"]), "elapsed_time": len(st["t"]) + 30,
                     "elevation_gain": round(gain, 1), "relative_effort": None, "tags": tags, "coros_label_id": None,
                     "gear_id": "g1" if d < TODAY - timedelta(weeks=20) else "g2"})
        d += timedelta(days=1)
    (SAMPLE / "activities.json").write_text(json.dumps(acts, ensure_ascii=False, indent=1))
    snap = lambda kind, key, rows, **kw: (HERE / "data" / "snapshots" / f"{kind}_{TODAY.isoformat()}.json").write_text(
        json.dumps({"source": "demo (synthetic)", "fetched": TODAY.isoformat(), "notes": "invented data", **kw, key: rows}, ensure_ascii=False, indent=1))
    snap("runs", "runs", runs, range=f"{START.isoformat()} → {TODAY.isoformat()}")
    snap("gear", "shoes", [
        {"id": "g1", "name": "Blue trainers", "description": "Bought 1/03/2025", "retired": False, "total_m": 610000, "brand": "Demo", "model": "Daily 1"},
        {"id": "g2", "name": "Red trainers", "description": "Bought 10/07/2026", "retired": False, "total_m": 380000, "brand": "Demo", "model": "Daily 2"}], runs={})

    # 120 days of watch health
    days = []
    for i in range(120, 0, -1):
        day = TODAY - timedelta(days=i - 1)
        base = 44 + 3 * math.sin(i / 20)
        hrv = round(base + rnd.gauss(0, 4))
        days.append({"date": day.isoformat(), "hrv": hrv, "hrv_lo": round(base - 6), "hrv_hi": round(base + 6), "hrv_base": round(base),
                     "rhr": round(51 + rnd.gauss(0, 1.5)), "steps": rnd.randint(6000, 14000), "stress": rnd.randint(20, 40),
                     "sleep_min": round(rnd.gauss(430, 35)), "deep_min": rnd.randint(60, 100), "light_min": rnd.randint(200, 260),
                     "rem_min": rnd.randint(80, 120), "awake_min": rnd.randint(10, 30), "load_short": rnd.randint(250, 400), "load_long": rnd.randint(280, 360)})
    snap("coros", "days", days, fitness={"vo2max": 49, "threshold_pace": "5:00", "pred_5k": "23:20", "pred_10k": "48:40", "pred_hm": "1:48:30", "pred_m": "3:52:00"})

    # races, a goal, a plan from 8 weeks ago to the goal, one review and one observation
    races = [{"id": next(r["id"] for r in runs if r["start_local"][:10] == x[0].isoformat()), "date": x[0].isoformat(),
              "name": next(r["name"] for r in runs if r["start_local"][:10] == x[0].isoformat()), "label_km": 21 if x[1] > 21 else float(x[1]),
              "official_time": None, "kind": "road", "use_in_model": True, "note": "", "confirmed": True} for x in RACES]
    goals = [{"date": GOAL.isoformat(), "race": "Winter 10K", "distance_km": 10, "status": "planned", "target": "47:30–48:00",
              "summary": "Even 4:45–4:48/km, then whatever is left from km 8.", "plan": "Start at **4:48/km** for the first 2 km, settle at 4:45, push from km 8."}]
    (HERE / "data" / "races.json").write_text(json.dumps({"races": races, "goals": goals}, ensure_ascii=False, indent=1))

    monday = TODAY - timedelta(days=TODAY.weekday()) - timedelta(weeks=8)
    weeks = []
    w = monday
    while w <= GOAL:
        i = (w - monday).days // 7
        phase = "base" if i < 4 else "10k"
        race_week = w <= GOAL < w + timedelta(days=7)
        deload = i % 4 == 3 and not race_week
        km_e, km_l = (6 if not deload else 5), min(12 + i, 18) if not race_week else 0
        days_ = {"tue": [{"t": "quality", "txt": "6×800 m at 4:35–4:40/km, 90\" jog" if phase == "10k" else "Easy 40' + 6 strides", "km": 8}],
                 "thu": [{"t": "easy", "txt": "Easy 40'", "km": km_e}], "sat": [{"t": "easy", "txt": "Easy 35'", "km": 5}]}
        if race_week:
            days_["sun"] = [{"t": "race", "txt": "Winter 10K: goal 47:30–48:00", "km": 10}]
        else:
            days_["sun"] = [{"t": "long", "txt": f"Long run {km_l} km, easy", "km": km_l}]
        weeks.append({"start": w.isoformat(), "phase": phase, "days": days_, "km": sum(x["km"] for v in days_.values() for x in v),
                      "long_km": km_l or 10, "legs": "none", "deload": deload, "tag": "race" if race_week else "", "football_ok": False})
        w += timedelta(weeks=1)
    plan = {"description": "Demo plan: base, then a 10K block.", "intro": "A made-up plan for the demo athlete: build easy volume, then one quality session a week towards a 10K.",
            "weeks": weeks,
            "phases": {"base": {"name": "Base", "desc": "Easy running, building volume"}, "10k": {"name": "10K block", "desc": "One quality session a week"}},
            "aims": {"v150": {"pace_s": 370, "warn_s": 390, "by": "race day"}},
            "paces": {"note": "From current fitness (VO₂max {vo2max}, threshold pace {threshold_pace}/km).",
                      "rows": [["Easy", "≈ 6:15–6:45", "< 151 (Z1)", "Easy and long runs"], ["10K pace", "4:45–4:50", "170–178", "Race-specific reps"]]},
            "rules": [{"kind": "warn", "title": "Pain rule", "html": "<p>Up to 3/10 while running and gone by the next morning is fine; more than that: rest and skip quality.</p>"}]}
    (HERE / "data" / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    last_week = (TODAY - timedelta(days=TODAY.weekday()) - timedelta(weeks=1)).isoformat()
    review = {"date": (TODAY - timedelta(days=TODAY.weekday() + 1)).isoformat(), "mode": "weekly", "weeks": [last_week],
              "verdict": "A steady week: all runs done, the long run stayed easy.",
              "volume": [{"week": last_week, "planned_km": 30, "actual_km": 29.5, "planned_runs": 4, "actual_runs": 4}],
              "readiness": "HRV inside its range all week.", "wins": [{"t": "Long run easy", "d": "92% of the time under LT1."}],
              "flags": [{"t": "One easy run steady", "d": "Thursday's 40' drifted to 155 bpm."}], "changes": [], "watch_next": ["Thursday's easy run under 150 bpm"],
              "notes": {"other": ["Demo review."]}, "coros": ""}
    (HERE / "data" / "reviews.json").write_text(json.dumps({"entries": [review]}, ensure_ascii=False, indent=1))
    (HERE / "data" / "observations.json").write_text(json.dumps({"body_tags": ["calf"], "entries": [
        {"date": (TODAY - timedelta(days=12)).isoformat(), "tag": "calf", "t": "Calf tight after intervals, 2/10",
         "points": [{"k": "What happened", "v": "Left calf **2/10** the morning after the 800s."}, {"k": "Adjustments", "v": "Easy run moved a day later."}]}]},
        ensure_ascii=False, indent=1))
    gym = examples()
    print(f"demo: {len(runs)} runs from {START} to {TODAY}, {len(days)} days of health, plan to {GOAL}, {gym} gym sessions")


def examples():
    """Gym sessions (a push and a leg day a week, handstand practice on a ladder), written as a Hevy CSV export into
    strength-files/ so the hevy_csv connector reads them at every demo build, and a daily score, so the strength module
    and both example plugins (examples/plugins/, switched on in demo/config.json) have something to show."""
    tpl = {"t-bench": ("Bench Press (Barbell)", "weight_reps", "chest"), "t-row": ("Bent Over Row (Barbell)", "weight_reps", "upper_back"),
           "t-squat": ("Squat (Barbell)", "weight_reps", "quadriceps"), "t-rdl": ("Romanian Deadlift (Barbell)", "weight_reps", "hamstrings"),
           "t-calf": ("Standing Calf Raise", "weight_reps", "calves"), "t-hs1": ("Handstand – Chest to Wall", "duration", "shoulders"),
           "t-hs2": ("Handstand – Shoulder Taps", "reps_only", "shoulders"), "t-hs3": ("Handstand – Wall Walk", "reps_only", "shoulders"),
           "t-hollow": ("Hollow Body Hold", "duration", "abdominals")}
    st = lambda kg=None, reps=None, s=None: {"type": "normal", "weight_kg": kg, "reps": reps, "duration_seconds": s, "rpe": None}
    ex = lambda t, sets: {"exercise_template_id": t, "title": tpl[t][0], "sets": sets}
    hs_start = TODAY - timedelta(weeks=5)
    workouts, d = [], TODAY - timedelta(weeks=12)
    while d < TODAY:
        wk = (d - (TODAY - timedelta(weeks=12))).days // 7
        exs, title = [], None
        if d.weekday() == 0:
            title, exs = "Push", [ex("t-bench", [st(50 + wk, 8)] * 3), ex("t-row", [st(45 + wk, 10)] * 3)]
        elif d.weekday() == 3:
            title, exs = "Legs", [ex("t-squat", [st(60 + 1.5 * wk, 6)] * 4), ex("t-rdl", [st(55 + wk, 8)] * 3), ex("t-calf", [st(40, 12)] * 3)]
        elif d >= hs_start and d.weekday() in (2, 5):
            title = "Handstand"
        if d >= hs_start and title:  # handstand practice: holds grow over 3 weeks, then the wall drills (step 2)
            day_i = (d - hs_start).days
            hold = min(60, 30 + day_i * 1.6)
            hs = [ex("t-hs1", [st(s=round(hold + 5)), st(s=round(hold + 2)), st(s=round(hold))])]  # 3 × 60" by week 3: step 1 passed
            if day_i > 21:
                hs = [ex("t-hs2", [st(reps=min(10, 4 + (day_i - 21) // 2))] * 2), ex("t-hs3", [st(reps=2)] * 2)]
            exs = hs + [ex("t-hollow", [st(s=min(60, 25 + day_i))])] + exs
        if exs:
            t0 = datetime(d.year, d.month, d.day, 18, 30, tzinfo=timezone.utc)
            workouts.append({"id": f"demo-{d.isoformat()}", "title": title, "start_time": t0.isoformat(),
                             "end_time": (t0 + timedelta(minutes=55 if title != "Handstand" else 20)).isoformat(), "exercises": exs})
        d += timedelta(days=1)
    sys.path.insert(0, str(HERE.parent / "build"))
    import strength_samples  # stdlib only, no config: writes an app's export from sessions
    kinds = {"normal": "working", "warmup": "warmup"}
    sessions = [{"start": w["start_time"], "end": w["end_time"], "title": w["title"], "exercises": [
        {"name": e["title"], "sets": [{k: v for k, v in (("kind", kinds[s["type"]]), ("kg", s["weight_kg"]), ("reps", s["reps"]),
                                                          ("seconds", s["duration_seconds"])) if v is not None} for s in e["sets"]]}
        for e in w["exercises"]]} for w in workouts]
    (HERE / "strength-files").mkdir(exist_ok=True)
    tz = json.loads((HERE / "config.json").read_text())["timezone"]
    (HERE / "strength-files" / "hevy_workouts.csv").write_text(strength_samples.write("hevy_csv", sessions, tz))
    plan = {"order": ["push", "legs", "handstand"], "plans": [{
        "date": (TODAY - timedelta(weeks=12)).isoformat(), "summary": "Demo plan: one push and one leg day a week, handstand practice",
        "priorities": ["injury-proofing", "stronger", "handstand"],
        "week": ["Mon: push", "Thu (evening, after the quality run): legs", "Wed and Sat: handstand, 10–15'"],
        "rules": ["Leg day on the hard day, 48 h+ before the long run.", "Main lifts 4–8 reps with 1–2 in reserve."],
        "changes": ["First plan."],
        "routines": [["Push · chest + back", "Mon, ~50'", [["Bench Press (Barbell)", "3 × 6–8", ""], ["Bent Over Row (Barbell)", "3 × 8–10", ""]]],
                     ["Legs · gym", "Thu PM, ~55'", [["Squat (Barbell)", "4 × 4–6", "2 in reserve"], ["Romanian Deadlift (Barbell)", "3 × 6–8", ""],
                                                     ["Standing Calf Raise", "3 × 8–12", "slow, 3\" down"]]],
                     ["Handstand", "Wed + Sat, 10–15'", [["Your current step", "10'", ""], ["Hollow Body Hold", "2 × 30–60\"", "the check before freestanding"]]]]}]}
    (HERE / "data" / "strength_plans.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    ladder = json.loads((HERE.parent / "examples" / "data" / "progressions" / "handstand.json").read_text())
    (HERE / "data" / "progressions").mkdir(exist_ok=True)
    (HERE / "data" / "progressions" / "handstand.json").write_text(json.dumps({**ladder, "start": hs_start.isoformat()}, ensure_ascii=False, indent=1))
    calf = [{"date": (TODAY - timedelta(days=i)).isoformat(), "score": sc} for i, sc in
            [(25, 0), (22, 1), (19, 0), (13, 1), (12, 2), (11, 2), (10, 1), (8, 1), (6, 0), (4, 0), (2, 0), (1, 0)]]
    calf[5]["note"] = "the morning after the 800s"
    (HERE / "data" / "scores.json").write_text(json.dumps({"calf": {
        "label": "Left calf", "what": "Morning tightness, 0–10, logged by the coach when reported", "scale": 10, "limit": 3,
        "rule": "3/10 or more → next run easy and short, no strides", "source": "agent", "days": calf}}, ensure_ascii=False, indent=1))
    return len(workouts)


if __name__ == "__main__":
    main()
