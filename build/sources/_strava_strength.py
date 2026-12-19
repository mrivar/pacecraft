"""Strava MCP's strength sets → gym sessions set by set (data/snapshots/strength_strava_mcp_<date>.json).

The agent half is strava_mcp.md → ## strength: it finds the strength activities (`search_activities`), asks
`get_strength_workout_details` for their sets and saves the answers verbatim in
`$SPORTS_CACHE_DIR/strava_strength/<date>.json`:

    {"fetched": "2026-11-02", "activities": [{"id": "123…", "name": "Legs", "start_local": "2026-11-02T18:00:00",
      "elapsed_time": 3900, "exercise_sets": [<the tool's sets, as it returned them>]}]}

This half reads every saved pull (a newer pull of an activity replaces an older one) and writes the snapshot through
strength_log.write_changes. Not `complete`: a pull covers recent weeks, not the whole history, so an activity it
doesn't hold is not taken as deleted.

What Strava's answer holds, and so the sessions: each set's exercise (Strava's own exercise library: a gym app's
"Single-Leg Hops" may arrive as "Plyo"), its muscle groups (the first one is taken as the main one), and the weight,
reps and time that were recorded, as display text in the athlete's units ("60.0 lb", "55s"). Not in it: warm-up or
drop sets (every set is `working`), RPE, notes, supersets. Consecutive sets of one exercise are one exercise.
Activities with no sets (a strength activity logged without them) are left out.

    cd build && python3 -m sources._strava_strength     # after the agent's pull; refresh.py builds the pages next
"""
import json
import re
import sys

sys.dont_write_bytecode = True

from config import CACHE_DIR  # noqa: E402

CONNECTOR, LABEL_ON_PAGES = "strava_mcp", "Strava"
LB, MI = 0.45359237, 1609.344  # kg per pound, metres per mile
YD = 0.9144  # metres per yard
FT = 0.3048  # metres per foot
# Strava's muscle groups → the snapshot's (schemas/snapshot.strength.json → muscle); others are left out
MUSCLE = {"abdominals": "abdominals", "abs": "abdominals", "obliques": "abdominals", "core": "abdominals",
          "abductors": "abductors", "adductors": "adductors", "biceps": "biceps", "calves": "calves", "chest": "chest",
          "forearms": "forearms", "glutes": "glutes", "hamstrings": "hamstrings", "lats": "lats",
          "lower back": "lower_back", "upper back": "upper_back", "middle back": "upper_back", "neck": "neck",
          "quadriceps": "quadriceps", "quads": "quadriceps", "shoulders": "shoulders", "trapezius": "traps",
          "traps": "traps", "triceps": "triceps", "full body": "full_body", "cardio": "cardio"}
# A word of Strava's exercise names ("Dumbbell Bulgarian Split Squats", "Overhead Barbell Press") → the snapshot's equipment
EQUIPMENT = {"barbell": "barbell", "dumbbell": "dumbbell", "kettlebell": "kettlebell", "machine": "machine",
             "cable": "machine", "smith": "machine", "band": "resistance_band", "trx": "suspension"}
NUM = r"(\d+(?:[.,]\d+)?)"


def number(s: str) -> float:
    return float(s.replace(",", "."))


def kg_of(text: str) -> float | None:
    """ "60.0 lb" → 27.22, "40.0 kg" → 40.0; None when the unit isn't one of those."""
    m = re.fullmatch(NUM + r"\s*(kg|kgs|lb|lbs)", text.strip().lower())
    if not m:
        return None
    v = number(m[1]) * (LB if m[2].startswith("lb") else 1)
    return round(v, 2) if v % 1 else int(v)


def seconds_of(text: str) -> int | None:
    """ "55s", "1m 5s", "1h 2m", "1:05", "1:02:03", "2 min" → seconds; None when it isn't a time."""
    t = text.strip().lower()
    if re.fullmatch(r"\d+(:\d{1,2}){1,2}", t):
        total = 0
        for part in t.split(":"):
            total = total * 60 + int(part)
        return total
    parts = re.findall(NUM + r"\s*(h|hr|hrs|hours?|m|min|mins|minutes?|s|sec|secs|seconds?)\b", t)
    if not parts or re.sub(NUM + r"\s*[a-z]+", "", t).strip():
        return None
    scale = {"h": 3600, "m": 60, "s": 1}
    return round(sum(number(v) * scale[u[0]] for v, u in parts))


def meters_of(text: str) -> float | None:
    """ "1.2 km", "500 m", "0.75 mi", "100 yd", "30 ft" → metres; None otherwise."""
    m = re.fullmatch(NUM + r"\s*(km|m|mi|yd|ft)", text.strip().lower())
    if not m:
        return None
    v = number(m[1]) * {"km": 1000, "m": 1, "mi": MI, "yd": YD, "ft": FT}[m[2]]
    return round(v, 1) if v % 1 else int(v)


def one_set(raw: dict, problems: list[str]) -> dict:
    """A set of Strava's answer → the snapshot's set; a value it can't read goes to `problems`, never guessed."""
    st = {"kind": "working"}
    for key, read, field in (("weight", kg_of, "kg"), ("duration", seconds_of, "seconds"), ("distance", meters_of, "meters")):
        text = (raw.get(key) or {}).get("value")
        if text is None:
            continue
        v = read(text)
        if v is None:
            problems.append(f"{raw.get('exercise_name')}: {key} {text!r} not read")
        else:
            st[field] = v
    reps = (raw.get("reps") or {}).get("value")
    if reps is not None:
        try:
            st["reps"] = int(number(reps))
        except ValueError:
            problems.append(f"{raw.get('exercise_name')}: reps {reps!r} not read")
    return st


def exercise_of(raw: dict) -> dict:
    name = raw.get("exercise_name") or "Exercise"
    out = {"name": name, "sets": []}
    muscles = [MUSCLE[m.strip().lower()] for m in raw.get("muscle_groups") or [] if m.strip().lower() in MUSCLE]
    muscles = list(dict.fromkeys(muscles))
    if muscles:
        out["muscle"], out["secondary"] = muscles[0], muscles[1:]
    eq = next((EQUIPMENT[w] for w in re.findall(r"[a-z]+", name.lower()) if w in EQUIPMENT), None)
    if eq:
        out["equipment"] = eq
    return out


def session(act: dict, problems: list[str]) -> dict | None:
    """One saved activity → a snapshot session; None when it has no sets."""
    exercises = []
    for raw in act.get("exercise_sets") or []:
        name = raw.get("exercise_name") or "Exercise"
        if not exercises or exercises[-1]["name"] != name:
            exercises.append(exercise_of(raw))
        exercises[-1]["sets"].append(one_set(raw, problems))
    if not exercises:
        return None
    from datetime import datetime, timedelta
    start = datetime.fromisoformat(act["start_local"])
    out = {"id": str(act["id"]), "start": start.isoformat(timespec="seconds"), "title": act.get("name") or "Strength",
           "exercises": exercises}
    if act.get("elapsed_time"):
        out["end"] = (start + timedelta(seconds=act["elapsed_time"])).isoformat(timespec="seconds")
    return out


def saved() -> dict[str, dict]:
    """{activity id: the newest saved answer for it} from every pull in the cache, oldest pull first."""
    folder = CACHE_DIR / "strava_strength"
    out: dict[str, dict] = {}
    for p in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        for a in json.loads(p.read_text()).get("activities", []):
            out[str(a["id"])] = a
    return out


def main():
    import strength_log
    acts = saved()
    if not acts:
        print(f"strava_mcp strength: no saved pulls in {CACHE_DIR / 'strava_strength'} (strava_mcp.md → ## strength)")
        return
    problems: list[str] = []
    out = [s for a in acts.values() if (s := session(a, problems))]
    path = strength_log.write_changes(CONNECTOR, LABEL_ON_PAGES, out, complete=False)
    print(f"strava_mcp strength: {len(out)} sessions with sets of {len(acts)} activities → "
          f"{path.name if path else 'no changes'}")
    for p in problems:
        print(f"  problem: {p}")


if __name__ == "__main__":
    main()
