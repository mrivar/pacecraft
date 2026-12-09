"""Where a new plan starts: the last weeks of running in one table, for the sports-plan skill.

    python3 plan_start.py            # last 12 weeks
    python3 plan_start.py --weeks 16

Per week (Monday to Sunday): km, runs, the longest run, and the share of easy runs (and long runs) that stayed easy
(median HR at or under LT1, from the HR stream; blank without HR). Then the averages a plan is built from:
typical week, typical long run, the longest run of the last 30 days (the spike check's baseline, docs/metrics.md)
and how steady the weeks were. Reads data/runs.json (metrics.py); works from Strava summaries alone (no HR yet).
"""

import argparse
import json
import statistics
import sys
from datetime import date, timedelta

sys.dont_write_bytecode = True
from config import DIST_U, KM_PER_UNIT, LT1, ROOT  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weeks", type=int, default=12)
    args = ap.parse_args()
    runs = json.loads((ROOT / "data" / "runs.json").read_text())["runs"]
    if not runs:
        sys.exit("No runs yet: pull recent runs (sports-setup step 4) or add the history first")
    last = max(date.fromisoformat(r["start_local"][:10]) for r in runs)
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    first = monday - timedelta(weeks=args.weeks)
    u = lambda m: m / 1000 / KM_PER_UNIT
    rows = []
    for i in range(args.weeks):
        a, b = first + timedelta(weeks=i), first + timedelta(weeks=i + 1)
        wk = [r for r in runs if a <= date.fromisoformat(r["start_local"][:10]) < b]
        easy = [r for r in wk if r.get("type") in ("easy", "long", "steady") and r.get("hr_med")]
        ok = sum(1 for r in easy if r["hr_med"] <= LT1)
        rows.append((a, sum(u(r["distance"]) for r in wk), len(wk), max((u(r["distance"]) for r in wk), default=0),
                     f"{ok}/{len(easy)}" if easy else ""))
    print(f"Week      {DIST_U:>6}  runs  longest  easy runs under LT1 ({LT1} bpm)")
    for a, km, n, lng, ez in rows:
        print(f"{a:%d %b}  {km:6.1f}  {n:4d}  {lng:7.1f}  {ez}")
    vols = [km for _, km, n, _, _ in rows if n]
    if not vols:
        sys.exit(f"No runs in the last {args.weeks} weeks (newest: {last})")
    longs = [lng for _, _, n, lng, _ in rows if n]
    cut30 = today - timedelta(days=30)
    long30 = max((u(r["distance"]) for r in runs if date.fromisoformat(r["start_local"][:10]) >= cut30), default=0)
    recent = vols[-4:]
    print(f"\nWeeks with running: {len(vols)} of {args.weeks}")
    print(f"Typical week: {statistics.median(vols):.0f} {DIST_U} (median), last 4 weeks {statistics.mean(recent):.0f} on average, "
          f"highest {max(vols):.0f}")
    print(f"Typical longest run: {statistics.median(longs):.1f} {DIST_U}; longest of the last 30 days: {long30:.1f} {DIST_U} "
          f"(a planned run more than 10% longer is a spike)")
    print(f"Runs a week: {statistics.median([n for _, _, n, _, _ in rows if n]):.0f} (median)")
    if len(vols) < args.weeks // 2:
        print("Few weeks with running: start the plan from the recent weeks, not the average")
    if (today - last).days > 14:
        print(f"Newest run {last}: {(today - last).days} days ago. Ask about the break before building on these numbers")


if __name__ == "__main__":
    main()
