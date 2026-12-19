"""Sample exports of the gym apps, written from sessions in the strength snapshot's shape (schemas/snapshot.strength.json).

The demo writes its gym log as a Hevy CSV export with this (demo/make_demo.py), so every demo build runs a strength
connector end to end; check_strength.py writes the same sessions in every format and reads them back through each
connector. The layouts are those the connectors are written for (their docstrings say where each comes from): this
checks the readers against what they expect, not against the apps themselves, which only a real export can do.

Stdlib only, and no config: make_demo.py imports it before any project is set up.

    write("hevy_csv", sessions, tz)    # → the file's text; sessions' start/end are local times ("2026-11-02T18:00:00")

strava_mcp isn't an export: it is the pull the agent saves from Strava's MCP (sources/_strava_strength.py), with the
values as the display text the MCP gives ("40.0 kg", "55s"). Times over a minute are written "5m 30s": the form of
those hasn't been seen in a real answer yet.
"""
import csv
import io
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

FORMATS = ("hevy_csv", "strong_csv", "fitbod_csv", "jefit_csv", "strava_mcp")
HEVY_KIND = {"warmup": "warmup", "working": "normal", "drop": "dropset", "failure": "failure"}
STRONG_KIND = {"warmup": "W", "drop": "D", "failure": "F"}


def _local(s: str, tz: ZoneInfo) -> datetime:
    """A session time as the app shows it: in the athlete's timezone."""
    t = datetime.fromisoformat(s)
    return t.astimezone(tz) if t.tzinfo else t.replace(tzinfo=tz)


def _minutes(s: dict, tz) -> int:
    return round((_local(s["end"], tz) - _local(s["start"], tz)).total_seconds() / 60) if s.get("end") else s.get("minutes", 0)


def _csv(header: list[str], rows: list[list], **kw) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n", **kw)
    w.writerow(header)
    w.writerows(rows)
    return out.getvalue()


def _num(x) -> str:
    return "" if x is None else str(x)


def write(fmt: str, sessions: list[dict], tz: str | ZoneInfo = "UTC") -> str:
    tz = ZoneInfo(tz) if isinstance(tz, str) else tz
    if fmt == "hevy_csv":
        rows = []
        for s in sessions:
            a, b = _local(s["start"], tz), _local(s.get("end") or s["start"], tz)
            for e in s["exercises"]:
                for i, st in enumerate(e["sets"]):
                    rows.append([s["title"], a.strftime("%-d %b %Y, %H:%M"), b.strftime("%-d %b %Y, %H:%M"), s.get("notes", ""),
                                 e["name"], _num(e.get("superset")), e.get("notes") or "", i, HEVY_KIND[st.get("kind", "working")],
                                 _num(st.get("kg")), _num(st.get("reps")), _num(st["meters"] / 1000 if st.get("meters") else None),
                                 _num(st.get("seconds")), _num(st.get("rpe"))])
        return _csv(["title", "start_time", "end_time", "description", "exercise_title", "superset_id", "exercise_notes",
                     "set_index", "set_type", "weight_kg", "reps", "distance_km", "duration_seconds", "rpe"], rows, quoting=csv.QUOTE_ALL)
    if fmt == "strong_csv":
        rows = []
        for s in sessions:
            m = _minutes(s, tz)
            for e in s["exercises"]:
                n = 0
                for st in e["sets"]:
                    kind = st.get("kind", "working")
                    n += kind == "working"
                    rows.append([_local(s["start"], tz).strftime("%Y-%m-%d %H:%M:%S"), s["title"], f"{m // 60}h {m % 60}m" if m >= 60 else f"{m}m",
                                 e["name"], STRONG_KIND.get(kind, n), st.get("kg") or 0, st.get("reps") or 0,
                                 (st.get("meters") or 0) / 1000, st.get("seconds") or 0, e.get("notes") or "", s.get("notes", ""),
                                 _num(st.get("rpe"))])
        return _csv(["Date", "Workout Name", "Duration", "Exercise Name", "Set Order", "Weight", "Reps", "Distance", "Seconds",
                     "Notes", "Workout Notes", "RPE"], rows, delimiter=";")
    if fmt == "fitbod_csv":
        rows = []
        for s in sessions:
            when = _local(s["start"], tz).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S +0000")
            for e in s["exercises"]:
                for st in e["sets"]:
                    rows.append([when, e["name"], st.get("reps") or 0, st.get("kg") or 0, st.get("seconds") or 0, st.get("meters") or 0,
                                 0, 0, "TRUE" if st.get("kind") == "warmup" else "FALSE", "", 1, ""])
        return _csv(["Date", "Exercise", "Reps", "Weight(kg)", "Duration(s)", "Distance(m)", "Incline", "Resistance", "isWarmup",
                     "Note", "multiplier", ""], rows)
    if fmt == "jefit_csv":
        sess, logs = [], []
        for i, s in enumerate(sessions, 1):
            a = _local(s["start"], tz)
            sess.append([i, int(a.timestamp()), _minutes(s, tz) * 60, a.strftime("%Y-%m-%d")])
            for e in s["exercises"]:
                packed = ",".join(f"{_num(st.get('kg')) or 0}x{st.get('reps') or 0}" for st in e["sets"] if st.get("kind") != "warmup")
                logs.append([len(logs) + 1, i, e["name"], a.strftime("%Y-%m-%d"), packed])
        return ("### WORKOUT SESSIONS ###\n" + _csv(["_id", "starttime", "total_time", "mydate"], sess)
                + "### EXERCISE LOGS ###\n" + _csv(["_id", "belongsession", "ename", "mydate", "logs"], logs))
    if fmt == "strava_mcp":
        def dur(sec):
            m, x = divmod(int(sec), 60)
            return f"{x}s" if not m else f"{m}m {x}s" if x else f"{m}m"
        acts = []
        for i, s in enumerate(sessions, 1):
            a = _local(s["start"], tz)
            sets = []
            for e in s["exercises"]:
                for st in e["sets"]:
                    x = {"exercise_name": e["name"], "muscle_groups": []}
                    if st.get("kg") is not None:
                        x["weight"] = {"value": f"{st['kg']:.1f} kg", "unit": "Volume"}
                    if st.get("reps") is not None:
                        x["reps"] = {"value": str(st["reps"]), "unit": "Steps"}
                    if st.get("seconds") is not None:
                        x["duration"] = {"value": dur(st["seconds"]), "unit": "Time"}
                    if st.get("meters") is not None:
                        x["distance"] = {"value": f"{st['meters'] / 1000:.2f} km", "unit": "Distance"}
                    sets.append(x)
            acts.append({"id": str(9000 + i), "name": s["title"], "start_local": a.strftime("%Y-%m-%dT%H:%M:%S"),
                         "elapsed_time": _minutes(s, tz) * 60, "exercise_sets": sets})
        return json.dumps({"fetched": "sample", "activities": acts}, ensure_ascii=False)
    raise ValueError(f"no sample writer for {fmt}: one of {', '.join(FORMATS)}")
