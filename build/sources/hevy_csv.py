"""Connector: Hevy's CSV export → gym sessions set by set (data/snapshots/strength_hevy_csv_<date>.json).

For Hevy without Pro (the API key needs Pro: the hevy connector). Hevy → Profile → Settings → Export & Import Data →
Export Workouts gives the whole log as a CSV file, one row per set. Put it in `strength-files/` in the project folder
(or config.json → strength_files); each refresh reads the newest one (sources/_strength_csv.py).

The file has no muscles or equipment (the API has them): the engine reads them from the exercise names (exercises.py),
so set the app to English before exporting. Weights come in kg or lb as the column's name says (weight_kg, weight_lbs).
The file has no ids either: they're made from the start and the title (`hevy_csv-<start>-<hash>`); moving to the API
later is safe, as sessions two connectors bring at the same time are one (strength_log.py).

The columns are read from what Hevy's exports are documented to hold, not yet from a real export: TESTED = "sample"
until one is checked. Stdlib only:
    cd build && python3 -m sources.hevy_csv [file.csv]
"""
import sys
from datetime import datetime

sys.dont_write_bytecode = True

from sources._strength_csv import Format, run  # noqa: E402

REQUIRES = 1
LABEL = "Hevy"
KIND = "files"
PROVIDES = {"strength"}
COST = "free (the export is in the free version)"
OFFICIAL = True
TESTED = "sample"
SETUP = """Log your gym sessions in Hevy. Without Hevy Pro: set Hevy's language to English, then Profile → Settings →
Export & Import Data → Export Workouts, and save the CSV in the strength-files folder of your project. Export again
whenever you want the Strength page to catch up. (With Pro, the hevy connector brings them by itself.)"""


def when(v: str) -> str:
    """'15 Jan 2024, 17:30' (or ISO) → '2024-01-15T17:30:00'."""
    v = v.strip()
    for f in ("%d %b %Y, %H:%M", "%d %B %Y, %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(v, f).isoformat()
        except ValueError:
            pass
    return datetime.fromisoformat(v).isoformat()


FORMAT = Format(
    connector="hevy_csv", label=LABEL,
    columns={"start": ("start_time",), "end": ("end_time",), "title": ("title",), "session_notes": ("description",),
             "exercise": ("exercise_title",), "superset": ("superset_id",), "exercise_notes": ("exercise_notes",),
             "set_kind": ("set_type",), "kg": ("weight_kg", "weight_lbs"), "reps": ("reps",),
             "distance": ("distance_km", "distance_miles"), "seconds": ("duration_seconds",), "rpe": ("rpe",)},
    when=when,
    set_kind=lambda v: {"warmup": "warmup", "dropset": "drop", "failure": "failure"}.get(v.strip().lower(), "working"),
    signature=("exercise_title", "set_type", "start_time"),
    kg_columns=("weight_kg",), lb_columns=("weight_lbs",), km_columns=("distance_km",), mile_columns=("distance_miles",),
)


def main():
    run(FORMAT)


if __name__ == "__main__":
    main()
