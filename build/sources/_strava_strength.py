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

Two activities for one session (the watch and a gym app both send it to Strava) are one: the one with more sets is
kept, and a copy written before is removed (`twins`). The agent copies Strava's answers into the file by hand, so the
file is checked: activities of the wrong shape are skipped and reported, an activity whose sets differ from an
earlier pull is reported (an edit, or a copying slip), and `--counts` lists the newest pull's sets per activity for
the agent to compare with the tool's answer.

Limits: Strava gives local time with no timezone, so it is read in config.json's timezone: a session abroad in
another timezone is off by the difference, and then not matched with a gym app's copy of it (docs/sources.md →
Strava MCP).

    cd build && python3 -m sources._strava_strength [--counts]    # after the agent's pull; refresh.py builds the pages next
"""
import json
import re
import sys
from datetime import datetime, timedelta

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
    start = datetime.fromisoformat(act["start_local"])
    out = {"id": str(act["id"]), "start": start.isoformat(timespec="seconds"), "title": act.get("name") or "Strength",
           "exercises": exercises}
    if act.get("elapsed_time"):
        out["end"] = (start + timedelta(seconds=act["elapsed_time"])).isoformat(timespec="seconds")
    return out


def shape_problems(act) -> list[str]:
    """What's wrong with one saved activity's shape (the agent writes the file by hand): [] when it can be read."""
    if not isinstance(act, dict):
        return ["an entry that isn't an object"]
    out = []
    if not re.fullmatch(r"\d+", str(act.get("id", ""))):
        out.append(f"id {act.get('id')!r} isn't a Strava id")
    try:
        datetime.fromisoformat(str(act.get("start_local")))
    except ValueError:
        out.append(f"start_local {act.get('start_local')!r} isn't a date and time")
    sets = act.get("exercise_sets")
    if not isinstance(sets, list):
        return out + ["exercise_sets isn't a list"]
    for i, x in enumerate(sets, 1):
        if not isinstance(x, dict) or not isinstance(x.get("exercise_name"), str):
            out.append(f"set {i} has no exercise_name")
            continue
        for k in ("weight", "reps", "duration", "distance"):
            if k in x and not (isinstance(x[k], dict) and isinstance(x[k].get("value"), str)):
                out.append(f"set {i} ({x['exercise_name']}): {k} isn't {{\"value\": \"…\"}}")
    return out


def saved(problems: list[str], counts: bool = False) -> dict[str, dict]:
    """{activity id: the newest saved answer for it} from every pull in the cache, oldest pull first.

    Checks what the agent copied: an activity of the wrong shape is skipped (in `problems`), and one whose sets differ
    between two pulls is reported, because it is either an edit on Strava or a copying slip: the agent fetches it again
    and keeps the right one. `counts`: prints each activity of the newest pull with its sets, for the agent to compare
    with what the tool returned."""
    folder = CACHE_DIR / "strava_strength"
    files = sorted(folder.glob("*.json")) if folder.is_dir() else []
    out: dict[str, dict] = {}
    seen: dict[str, str] = {}
    for p in files:
        try:
            acts = json.loads(p.read_text()).get("activities", [])
        except (ValueError, AttributeError) as e:
            problems.append(f"{p.name}: not readable JSON ({e}): skipped")
            continue
        for a in acts:
            bad = shape_problems(a)
            if bad:
                problems.append(f"{p.name}: activity {a.get('id') if isinstance(a, dict) else '?'}: " + "; ".join(bad) + ": skipped")
                continue
            i = str(a["id"])
            if i in out and out[i]["exercise_sets"] != a["exercise_sets"]:
                old, new = out[i]["exercise_sets"], a["exercise_sets"]
                k = next((n for n, (x, y) in enumerate(zip(old, new)) if x != y), min(len(old), len(new)))
                problems.append(f"activity {i} ({a.get('name')}): sets differ between {seen[i]} and {p.name} "
                                f"({len(old)} → {len(new)} sets, from set {k + 1}): an edit on Strava, or a copying slip: "
                                f"fetch it again and keep the right answer")
            out[i], seen[i] = a, p.name
    if counts and files:
        newest = files[-1].name
        print(f"  {newest}: the sets of each activity, to compare with the tool's answer:")
        for i, a in out.items():
            if seen[i] == newest:
                weights = sum(1 for x in a["exercise_sets"] if "weight" in x)
                print(f"    {i} {a['start_local'][:10]} {a.get('name')}: {len(a['exercise_sets'])} set{'s' * (len(a['exercise_sets']) != 1)} ({weights} with a weight)")
    return out


def twins(sessions: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """The same session as two Strava activities (the watch and a gym app both send it) → one: (kept, {folded id: kept
    id}). The one with more sets is kept, then the one with more weights, then the older activity (the lower id)."""
    import strength_log
    rank = lambda s: (-sum(len(e["sets"]) for e in s["exercises"]),
                      -sum(1 for e in s["exercises"] for x in e["sets"] if x.get("kg")), int(s["id"]))
    span = lambda s: (strength_log.when(s["start"]), strength_log.when(s.get("end") or s["start"]))
    kept, folded = [], {}
    for s in sorted(sessions, key=rank):
        twin = next((k for k in kept if strength_log.same(*span(k), *span(s))), None)
        if twin:
            folded[s["id"]] = twin["id"]
        else:
            kept.append(s)
    return sorted(kept, key=lambda s: s["start"]), folded


def main():
    import strength_log
    problems: list[str] = []
    acts = saved(problems, counts="--counts" in sys.argv)
    if not acts:
        print(f"strava_mcp strength: no saved pulls in {CACHE_DIR / 'strava_strength'} (strava_mcp.md → ## strength)")
        for p in problems:
            print(f"  problem: {p}")
        return
    out, folded = twins([s for a in acts.values() if (s := session(a, problems))])
    path = strength_log.write_changes(CONNECTOR, LABEL_ON_PAGES, out, complete=False, gone=list(folded))
    print(f"strava_mcp strength: {len(out)} sessions with sets of {len(acts)} activities"
          + (f" ({len(folded)} were a second copy of one)" if folded else "") + f" → {path.name if path else 'no changes'}")
    for a, b in folded.items():
        print(f"  the same session: {a} is a copy of {b}, kept as {b}")
    for p in problems:
        print(f"  problem: {p}")


if __name__ == "__main__":
    main()
