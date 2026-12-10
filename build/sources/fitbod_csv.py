"""Connector: Fitbod's CSV export → gym sessions set by set (data/snapshots/strength_fitbod_csv_<date>.json).

Fitbod has no API the engine can call: Fitbod → Settings → Export Workout Data gives the whole log as a CSV file
(WorkoutExport.csv), one row per set. Put it in `strength-files/` in the project folder (or config.json →
strength_files); each refresh reads the newest one (sources/_strength_csv.py).

What the file holds, and what it doesn't:
- columns `Date, Exercise, Reps, Weight(kg), Duration(s), Distance(m), Incline, Resistance, isWarmup, Note, multiplier`:
  weights always in kg (lb are converted by the app), time in seconds, distance in metres;
- one time per workout, its start: no end and no duration, so a session's minutes are unknown (0 on the pages);
- no workout name: every session is "Workout";
- `multiplier` (0, 1, 2, 4…) isn't documented and is left out: weights are as Fitbod logs them;
- no muscles or equipment: the engine reads them from the exercise names (exercises.py), so set the app to English.

The columns come from a sample export (2020) and two open-source readers of the file, not from Fitbod's documentation:
TESTED = "sample" until a current export is checked. Stdlib only:
    cd build && python3 -m sources.fitbod_csv [WorkoutExport.csv]
"""
import sys
from datetime import datetime

sys.dont_write_bytecode = True

from sources._strength_csv import Format, run  # noqa: E402

REQUIRES = 1
LABEL = "Fitbod"
KIND = "files"
PROVIDES = {"strength"}
COST = "a Fitbod subscription (the app needs one)"
OFFICIAL = True
TESTED = "sample"
SETUP = """Log your gym sessions in Fitbod. To bring them in: set Fitbod's language to English, then Fitbod → Settings →
Export Workout Data, and save the CSV in the strength-files folder of your project. Export again whenever you want the
Strength page to catch up. Fitbod's export has no session length, so the pages can't show minutes per session."""


def when(v: str) -> str:
    """'2021-12-27 10:02:51 +0000' → '2021-12-27T10:02:51+00:00'."""
    v = v.strip()
    try:
        return datetime.strptime(v, "%Y-%m-%d %H:%M:%S %z").isoformat()
    except ValueError:
        return datetime.fromisoformat(v).isoformat()


FORMAT = Format(
    connector="fitbod_csv", label=LABEL,
    columns={"start": ("Date",), "exercise": ("Exercise",), "reps": ("Reps",), "kg": ("Weight(kg)",),
             "seconds": ("Duration(s)",), "distance": ("Distance(m)",), "set_kind": ("isWarmup",)},
    when=when,
    set_kind=lambda v: "warmup" if v.strip().lower() == "true" else "working",
    signature=("Exercise", "isWarmup", "multiplier"),
    kg_columns=("Weight(kg)",), meter_columns=("Distance(m)",),
)


def main():
    run(FORMAT)


if __name__ == "__main__":
    main()
