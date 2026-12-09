"""Personal climb factor for "effort-km" (km + climb / F): does F = 100 m per km fit this athlete?

Splits every easy/steady/long run since config.json → recent_from with an altitude stream into 200 m stretches (after a 10' warm-up). Within each run,
each stretch's effort speed ((metres + metres climbed × 1000 / F) / seconds) is shifted to the run's mean HR along the between-run
HR/speed slope (runs.json → hr_speed_slope), and climbing stretches (≥ 3%) are compared with flat ones (|grade| ≤ 1%) of the same
run. The F where that difference is ~0 is the personal factor. Prints the difference (m/s, climbing minus flat) per F and the
number of runs that have both kinds of stretches (at least 3 each).

Run from build/: python3 climb_fit.py. Result on 2026-11-15: only 5 qualifying runs, and the difference stayed positive up to
F = 200 (climbing "free"), mostly HR lag on short climbs: too little data, so build.py keeps TRAIL_CLIMB_M = 100.
Rerun when there are 15+ qualifying runs (hilly long runs with altitude); README → Metric definitions → Trail effort-km/h.
"""
import gzip
import json
import os
import statistics as st
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
SEG, UP, FLAT, MIN_EACH = 200, 0.03, 0.01, 3


def stretches():
    doc = json.loads((DATA / "runs.json").read_text())
    from config import CACHE_DIR, RECENT_FROM
    cache = CACHE_DIR / "streams"
    out = defaultdict(list)  # run id → [(grade, metres, climb, seconds, hr)]
    for r in doc["runs"]:
        if r["start_local"] < RECENT_FROM or not r.get("has_alt") or r["type"] not in ("easy", "steady", "long"):
            continue
        f = cache / f"{r['id']}.json.gz"
        if not f.exists():
            continue
        s = json.loads(gzip.open(f).read())
        t, d, hr, alt = s["t"], s["d"], s["hr"], s["alt"]
        last, a_ = None, []
        for a in alt:
            last = a if a is not None else last
            a_.append(last)
        j, k, n = 0, 1, len(t)
        while True:
            i = j
            while i < n - 1 and (d[i] is None or d[i] < k * SEG):
                i += 1
            if i >= n - 1:
                break
            if None not in (d[i], d[j], a_[i], a_[j]) and t[i] > t[j] and t[j] > 600:
                hs = [h for h in hr[j:i + 1] if h]
                if hs:
                    out[r["id"]].append(((a_[i] - a_[j]) / (d[i] - d[j]), d[i] - d[j], a_[i] - a_[j], t[i] - t[j], st.mean(hs)))
            j, k = i, k + 1
    return out, doc["hr_speed_slope"]


def gap(by, slope, f):
    diffs = []
    for xs in by.values():
        mh = st.mean(x[4] for x in xs)
        e = lambda x: (x[1] + max(x[2], 0) * 1000 / f) / x[3] + (mh - x[4]) / slope
        up = [e(x) for x in xs if x[0] >= UP]
        flat = [e(x) for x in xs if abs(x[0]) <= FLAT]
        if len(up) >= MIN_EACH and len(flat) >= MIN_EACH:
            diffs.append((st.mean(up) - st.mean(flat), len(up)))
    if not diffs:
        return None, 0
    return sum(a * w for a, w in diffs) / sum(w for _, w in diffs), len(diffs)


if __name__ == "__main__":
    by, slope = stretches()
    print(f"{sum(len(v) for v in by.values())} stretches from {len(by)} runs")
    for f in (60, 80, 100, 120, 150, 200):
        g, n = gap(by, slope, f)
        print(f"F = {f:3d} m per km: climbing − flat = {g:+.2f} m/s over {n} runs" if g is not None else f"F = {f}: no runs")
