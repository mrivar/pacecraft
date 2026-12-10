"""Connector: Strong's CSV export → gym sessions set by set (data/snapshots/strength_strong_csv_<date>.json).

Strong has no API the engine can call: the app exports the whole log as a CSV file, one row per set (Strong →
Settings → Export Strong Data). Put the file in `strength-files/` in the project folder (or config.json →
strength_files); each refresh reads the newest one (sources/_strength_csv.py). Export again whenever you want the
pages to catch up: the snapshot only adds what changed.

The file has no muscles or equipment: the engine reads them from the exercise names (exercises.py), so set the app to
English before exporting. Weights are in the app's unit: a `Weight Unit` column when the export has one, else the
athlete's units (config.json → units). Ids are made from the start and the title (`strong_csv-<start>-<hash>`).

The columns are read from what Strong's exports are documented to hold by the apps that import them (Hevy's help,
RepStack, openweight), not yet from a real export: TESTED = "sample" until one is checked. Stdlib only:
    cd build && python3 -m sources.strong_csv [file.csv]
"""
import sys

sys.dont_write_bytecode = True

from sources._strength_csv import Format, run  # noqa: E402

REQUIRES = 1
LABEL = "Strong"
KIND = "files"
PROVIDES = {"strength"}
COST = "free (the export is in the free version)"
OFFICIAL = True
TESTED = "sample"
SETUP = """Log your gym sessions in Strong. To bring them in: set Strong's language to English, then Strong → Settings →
Export Strong Data → CSV, and save the file in the strength-files folder of your project. Export again whenever you
want the Strength page to catch up."""


def set_kind(v: str):
    v = v.strip().upper()
    if v.startswith("REST"):
        return None
    return {"W": "warmup", "D": "drop", "F": "failure"}.get(v[:1], "working")


FORMAT = Format(
    connector="strong_csv", label=LABEL,
    columns={"start": ("Date",), "title": ("Workout Name",), "duration": ("Duration", "Workout Duration"),
             "exercise": ("Exercise Name",), "set_kind": ("Set Order",), "kg": ("Weight",), "weight_unit": ("Weight Unit",),
             "reps": ("Reps",), "distance": ("Distance",), "distance_unit": ("Distance Unit",), "seconds": ("Seconds",),
             "exercise_notes": ("Notes",), "session_notes": ("Workout Notes",), "rpe": ("RPE",)},
    when=lambda v: v.strip().replace(" ", "T", 1),
    set_kind=set_kind,
    signature=("Workout Name", "Exercise Name", "Set Order"),
)


def main():
    run(FORMAT)


if __name__ == "__main__":
    main()
