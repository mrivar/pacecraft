"""Test bench for "pace at 150 bpm now" (README → Metric definitions → v150): every model in MODELS, scored on the
whole history since 2023 from data/runs.json. Stdlib only:
    python3 v150_compare.py [--since 2023-01-01]

Scores (s/km, lower is better):
- forecast: how far each easy/long run's value lands from what the model said the day before. Single runs scatter
  ~±30 s/km, so this has a floor no model beats; what matters is the gap between models. `cover` = share of runs
  that had a forecast (models with a high minimum skip sparse periods, which flatters them).
- jump: mean change of the weekly value from one week to the next (the noise you see on the pages).
- hindsight: mean distance to the centred 4-month median of easy/long runs (uses later runs; the newest 60 days aren't scored).
Read the three together: a model can look smooth only because it lags.

To try a new model, add a function (points, day) → sec/km or None to MODELS. `points` are (date, sec/km, run).
"""
import argparse
import json
import math
import statistics as st
from datetime import date, timedelta

import pages.common as b  # the shared data and helpers (build.py split into pages/ on 2026-12-09)


def pts(keep):
    return [(b.day(r), 1000 / r["v150"], r) for r in b.RUNS
            if r.get("v150") and 2.0 < r["v150"] < 5 and r["start_local"] >= "2023-01-01" and keep(r)]


ALL = pts(lambda r: r["type"] != "race")
EASY = pts(lambda r: r["type"] in b.V150_TYPES)


def window(P, d, days):
    return [(y, (d - dd).days, r) for dd, y, r in P if d - timedelta(days=days - 1) <= dd <= d]


def wmedian(vw):
    vw = sorted(vw)
    half, acc = sum(w for _, w in vw) / 2, 0.0
    for v, w in vw:
        acc += w
        if acc >= half:
            return v


def plain(P, days=60, n=4):
    def f(d):
        w = [y for y, _, _ in window(P, d, days)]
        return st.median(w) if len(w) >= n else None
    return f


def fade(P, days=60, n=4):
    """Linear fade: weight 1 on the day → 0 at `days` (tried 2026-10-28: noisier when runs are sparse)."""
    def f(d):
        w = [(y, 1 - a / days) for y, a, _ in window(P, d, days)]
        return wmedian(w) if len(w) >= n else None
    return f


def steady_w(P, days=60, n=4):
    """Each run weighted by √(steady minutes): long steady runs count more."""
    def f(d):
        w = [(y, math.sqrt(r["steady_n"])) for y, _, r in window(P, d, days)]
        return wmedian(w) if len(w) >= n else None
    return f


PAIRS = json.loads((b.DATA / "v150_pairs.json").read_text())["runs"] if (b.DATA / "v150_pairs.json").exists() else {}


def pooled(P, days=60, n=4):
    """All steady points of the window's runs in one median (each point shifted to 150 bpm on its own), so every steady
    minute counts the same and long steady runs weigh most (asked 2026-11-01; first scored at the 29 Nov block review)."""
    def f(d):
        w = window(P, d, days)
        vals = [x for _, _, r in w for x in PAIRS.get(r["id"], [])]
        return st.median(vals) if len(w) >= n and vals else None
    return f


def blend(P, days=60, n=3, full=12):
    """Plain median and linear fade mixed by how many runs the window holds: weight on the fade = runs / `full`
    (capped at 1), so sparse windows lean on the stable median and full ones on the fade, which reacts sooner
    (the athlete's idea, 2026-11-29: the fade jumped on 11 Oct 2026 with 3 runs, 7:23 vs 6:34, but read 5:52 vs 5:59
    with 21 runs on 29 Nov)."""
    p, fd = plain(P, days, n), fade(P, days, n)
    def f(d):
        a, c = p(d), fd(d)
        if a is None or c is None:
            return None
        k = min(1.0, len(window(P, d, days)) / full)
        return (1 - k) * a + k * c
    return f


def switch(P, days=60, n=3, at=10):
    """Plain median under `at` runs in the window, linear fade from `at` on (the hard-switch version of blend)."""
    p, fd = plain(P, days, n), fade(P, days, n)
    return lambda d: fd(d) if len(window(P, d, days)) >= at else p(d)


MODELS = {
    "old (≤ 28 Oct 2026): all types, 60 d, min 6": plain(ALL, 60, 6),
    "current: easy/long, 60 d, min 3": plain(EASY, 60, 3),
    "easy/long, 60 d, min 4": plain(EASY, 60, 4),
    "easy/long, 90 d, min 4": plain(EASY, 90, 4),
    "easy/long, 60 d fading, min 3": fade(EASY, 60, 3),
    "easy/long, 60 d √steady, min 3": steady_w(EASY, 60, 3),
    "easy/long, 60 d pooled steady points, min 3": pooled(EASY, 60, 3),
    "easy/long, 60 d median→fade blend (full at 12)": blend(EASY, 60, 3, 12),
    "easy/long, 60 d median, fade from 10 runs": switch(EASY, 60, 3, 10),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2023-01-01")
    since = date.fromisoformat(ap.parse_args().since)
    last = date.fromisoformat(b.UPDATED)
    runs = [(d, y) for d, y, _ in EASY if d >= since]
    mondays = []
    m = since - timedelta(days=since.weekday())
    while m <= last:
        mondays.append(m)
        m += timedelta(days=7)

    def hindsight(d):
        if d > last - timedelta(days=60):
            return None
        w = [y for dd, y, _ in EASY if abs((dd - d).days) <= 60]
        return st.median(w) if len(w) >= 4 else None

    print(f"{len(runs)} easy/long runs with a value since {since}\n")
    print(f"{'model':46} {'forecast':>8} {'cover':>6} {'weeks':>6} {'jump':>6} {'hindsight':>9}")
    for name, f in MODELS.items():
        fe = [abs(y - p) for d, y in runs if (p := f(d - timedelta(days=1))) is not None]
        wk = [(m, v) for m in mondays if (v := f(min(m + timedelta(days=6), last))) is not None]
        jumps = [abs(c[1] - a[1]) for a, c in zip(wk, wk[1:]) if (c[0] - a[0]).days == 7]
        hd = [abs(v - h) for m, v in wk if (h := hindsight(m + timedelta(days=6))) is not None]
        fmt = lambda xs: f"{st.mean(xs):.1f}" if xs else "–"
        print(f"{name:46} {fmt(fe):>8} {len(fe) / len(runs):6.0%} {len(wk):6} {fmt(jumps):>6} {fmt(hd):>9}")


if __name__ == "__main__":
    main()
