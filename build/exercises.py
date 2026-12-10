"""What an exercise is, from its name: primary and secondary muscles, equipment and the kind of set it records.

Strength apps differ in what they say about an exercise. Hevy's API gives each one's muscles, equipment and type; a
Strong or Hevy CSV export gives only its name ("Bench Press (Barbell)"). The connectors pass on what their source has
and nothing more (docs/connectors.md → rules); the engine fills the rest here, the same way for every source, so the
Strength page reads alike whichever app the sessions came from. What the source says always wins over these guesses.

    python3 exercises.py "Romanian Deadlift (Dumbbell)" "Pull Up (Weighted)"    # what the rules make of names

The vocabulary is schemas/snapshot.strength.json's (muscles, equipment, types). Names are matched in English: the
apps export them in the language they're set to, so the setup asks for English (docs/connectors.md → Strength).
Stdlib only, no config: a connector or a test can import it.
"""
import re
import sys

# The equipment in brackets at the end of the name, as Strong and Hevy write it: "Squat (Barbell)"
EQUIPMENT = [(r"smith|machine|cable|lever|sled", "machine"), (r"barbell|ez ?bar|trap ?bar|olympic", "barbell"),
             (r"dumbbell", "dumbbell"), (r"kettlebell", "kettlebell"), (r"band", "resistance_band"), (r"plate", "plate"),
             (r"trx|suspension|ring", "suspension"), (r"body ?weight|bodyweight", "none")]
EQUIPMENT = [(re.compile(rx, re.I), eq) for rx, eq in EQUIPMENT]
BRACKET = re.compile(r"\(([^)]*)\)\s*$")

# Primary muscle, then secondary ones, from the name; first match wins, so the specific comes before the general
# ("leg curl" before "curl", "romanian deadlift" before "deadlift", "upright row" before "row").
MUSCLES = [
    (r"calf|calves|pogo|single.?leg hop|ankle hop", "calves", []),
    (r"leg raise|knee raise|knee drive|toes to bar", "abdominals", []),
    (r"hip ab|abduct", "abductors", []),
    (r"hip ad|adduct|copenhagen", "adductors", []),
    (r"leg curl|nordic|hamstring", "hamstrings", []),
    (r"romanian|rdl|stiff.?leg|straight.?leg deadlift|good morning|single.?leg deadlift", "hamstrings", ["glutes", "lower_back"]),
    (r"hip thrust|glute|kickback|bridge", "glutes", ["hamstrings"]),
    (r"back extension|hyperextension|superman", "lower_back", ["glutes", "hamstrings"]),
    (r"deadlift|rack pull|swing|clean|snatch", "glutes", ["hamstrings", "lower_back", "quadriceps"]),
    (r"leg extension|sissy", "quadriceps", []),
    (r"squat|leg press|lunge|split|step.?up|pistol|hack|box jump|jump squat|wall sit", "quadriceps", ["glutes", "hamstrings"]),
    (r"jump|hop|bound|pogo|skip", "quadriceps", ["calves", "glutes"]),
    (r"upright row", "shoulders", ["traps"]),
    (r"shrug", "traps", []),
    (r"face pull|reverse fly|rear delt|external rotation|internal rotation|halo", "shoulders", ["upper_back"]),
    (r"overhead press|shoulder press|military|arnold|push press|handstand|pike push", "shoulders", ["triceps"]),
    (r"lateral raise|front raise|raise", "shoulders", []),
    (r"pull.?up|chin.?up|pulldown|pull.?over|muscle.?up", "lats", ["biceps", "upper_back"]),
    (r"row", "upper_back", ["lats", "biceps"]),
    (r"bench|chest press|chest fly|pec|fly|push.?up|press up", "chest", ["triceps", "shoulders"]),
    (r"dip", "triceps", ["chest", "shoulders"]),
    (r"tricep|pushdown|skull|close.?grip|overhead extension|kickback", "triceps", []),
    (r"dead hang", "upper_back", ["forearms"]),
    (r"wrist|forearm|grip|farmer|brachioradialis", "forearms", []),
    (r"curl", "biceps", ["forearms"]),
    (r"crunch|sit.?up|plank|leg raise|knee raise|ab wheel|rollout|twist|pallof|dead bug|hollow|v.?up|toes to bar|"
     r"windmill|wiper|halo|carry|side bend|l.?sit|^core$", "abdominals", []),
    (r"total body|full body", "full_body", []),
    (r"neck", "neck", []),
    (r"run|walk|hik|bike|cycl|row(ing|er)|ski|elliptical|stair|treadmill|jump rope|burpee", "cardio", []),
]
MUSCLES = [(re.compile(rx, re.I), m, sec) for rx, m, sec in MUSCLES]


def equipment_of(name: str) -> str | None:
    b = BRACKET.search(name)
    if not b:
        return None
    return next((eq for rx, eq in EQUIPMENT if rx.search(b[1])), None)


def muscles_of(name: str) -> tuple[str | None, list[str]]:
    base = BRACKET.sub("", name)
    return next(((m, list(sec)) for rx, m, sec in MUSCLES if rx.search(base)), (None, []))


def type_of(name: str, sets: list[dict]) -> str:
    """What a set records, from the bracket ("(Weighted)", "(Assisted)") and what the sets hold."""
    b = (BRACKET.search(name) or [None, ""])[1].lower()
    kg = any(s.get("kg") for s in sets)
    reps = any(s.get("reps") for s in sets)
    secs = any(s.get("seconds") for s in sets)
    meters = any(s.get("meters") for s in sets)
    if "assist" in b:
        return "bodyweight_assisted"
    if "weighted" in b:
        return "bodyweight_weighted"
    if meters:
        return "short_distance_weight" if kg else "distance_duration"
    if secs and not reps:
        return "weight_duration" if kg else "duration"
    return "weight_reps" if kg else "reps_only"


def describe(ex: dict) -> dict:
    """An exercise of a strength snapshot with muscle, secondary, equipment and type filled where the source left them out."""
    out = dict(ex)
    if not out.get("muscle"):
        m, sec = muscles_of(out["name"])
        out["muscle"] = m
        out.setdefault("secondary", sec)
    out.setdefault("secondary", [])
    if not out.get("equipment"):
        out["equipment"] = equipment_of(out["name"])
    if not out.get("type"):
        out["type"] = type_of(out["name"], out.get("sets") or [])
    return out


if __name__ == "__main__":
    for n in sys.argv[1:]:
        d = describe({"name": n, "sets": []})
        print(f"{n}: {d['muscle'] or '?'} (+ {', '.join(d['secondary']) or '–'}), {d['equipment'] or '?'}, {d['type']}")
