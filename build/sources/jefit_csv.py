"""Connector: JEFIT's data export → gym sessions set by set (data/snapshots/strength_jefit_csv_<date>.json).

JEFIT → jefit.com → Settings → Data Controls → Export Data gives one CSV file with several sections, each a table
under a `### NAME ###` line. Two are read:
- `### WORKOUT SESSIONS ###`: `_id`, `starttime` (Unix seconds), `mydate` (YYYY-MM-DD);
- `### EXERCISE LOGS ###`: `belongsession` (the session's `_id`), `ename` (the exercise), `logs`: every set of that
  exercise packed in one cell, `weight x reps` separated by commas (`60x10,70x8`).
Put the file in `strength-files/` in the project folder (or config.json → strength_files); each refresh reads the
newest one (sources/_strength_csv.py).

What the file doesn't say: the weight unit (taken as the athlete's units, config.json → units), warm-ups, RPE, the
session's end, and its name (every session is "Workout"). A session without `starttime` is put at noon of its date,
so it counts on the right day. Muscles and equipment come from the exercise names (exercises.py).

Read from one open-source converter of the file (JeFit2Hevy, 2024–25), not from JEFIT's documentation, which doesn't
describe it: TESTED = "sample" until a real export is checked. Stdlib only:
    cd build && python3 -m sources.jefit_csv [export.csv]
"""
import csv
import io
import sys
from datetime import datetime, timezone

sys.dont_write_bytecode = True

from config import IMPERIAL  # noqa: E402
from sources._strength_csv import LB, Format, number, run  # noqa: E402

REQUIRES = 1
LABEL = "JEFIT"
KIND = "files"
PROVIDES = {"strength"}
COST = "free (the export is in every account)"
OFFICIAL = True
TESTED = "sample"
SETUP = """Log your gym sessions in JEFIT. To bring them in: on jefit.com, Settings → Data Controls → Export Data, and save
the file in the strength-files folder of your project. Export again whenever you want the Strength page to catch up.
Weights are read in your units (config.json → units), so keep JEFIT on the same ones."""

SESSIONS, LOGS = "### WORKOUT SESSIONS ###", "### EXERCISE LOGS ###"


def sections(raw: bytes) -> dict[str, list[dict]]:
    """{section marker: rows} for each `### … ###` table of the file."""
    out, name, lines = {}, None, []

    def close():
        if name and lines:
            out[name] = list(csv.DictReader(io.StringIO("\n".join(lines))))
    for line in raw.decode("utf-8-sig", "replace").splitlines():
        if line.startswith("#"):
            close()
            name, lines = (line.strip() if line.strip().endswith("###") else None), []
        elif name and line.strip():
            lines.append(line)
    close()
    return out


def detect(raw: bytes) -> bool:
    head = raw[:200000]
    return SESSIONS.encode() in head and LOGS.encode() in head


def parse(raw: bytes) -> list[dict]:
    sec = sections(raw)
    starts = {}
    for r in sec.get(SESSIONS, []):
        ts = number(r.get("starttime", ""))
        if ts:
            starts[r["_id"]] = datetime.fromtimestamp(ts, timezone.utc).isoformat()
        elif r.get("mydate"):
            starts[r["_id"]] = f"{r['mydate'].strip()}T12:00:00"
    out: dict[str, dict] = {}
    for r in sec.get(LOGS, []):
        sid, name = r.get("belongsession", "").strip(), (r.get("ename") or "").strip()
        start = starts.get(sid) or (f"{r['mydate'].strip()}T12:00:00" if r.get("mydate") else None)
        if not (start and name):
            continue
        s = out.setdefault(sid, {"id": f"jefit_csv-{sid}", "start": start, "title": "Workout", "exercises": []})
        sets = []
        for part in (r.get("logs") or "").split(","):
            w, _, reps = part.strip().lower().partition("x")
            kg, n = number(w), number(reps)
            if not n:  # no reps: not a set this format can say
                continue
            st = {"kind": "working", "kg": round(kg * LB, 2) if kg and IMPERIAL else kg, "reps": int(n)}
            sets.append({k: v for k, v in st.items() if v not in (None, 0)})
        if sets:
            s["exercises"].append({"name": name, "sets": sets})
    return sorted((s for s in out.values() if s["exercises"]), key=lambda s: s["start"])


FORMAT = Format(connector="jefit_csv", label=LABEL, columns={}, when=str, parse=parse, detect=detect)


def main():
    run(FORMAT)


if __name__ == "__main__":
    main()
