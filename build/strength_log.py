"""The gym log: every strength session from every connector, merged, in one shape (schemas/snapshot.strength.json).

Strength connectors (build/sources/: hevy, hevy_csv, strong_csv…) write `strength_<connector>_<date>.json` snapshots
with `write_changes`: only the sessions that are new or changed since their previous snapshots, and a `deleted` entry
for one the source no longer has, so a daily pull of a whole history adds a few lines, not a copy of it. `sessions()`
reads them back for metrics.py:

- per connector, later snapshots override earlier ones by id; `deleted` removes one;
- across connectors, **the first to bring a session owns it** (by snapshot date; on the same day, the connector named
  first in config.json → sources) (as runs do, docs/connectors.md → The same run from two
  sources): a session of another connector starting within SAME_SESSION_S of it, or overlapping it by
  SAME_SESSION_OVERLAP of the shorter, is the same one (the history imported
  from Strong into Hevy, or a CSV export next to the API) and only adds its id to the owner's `alt_ids`;
- muscles, equipment and type the source left out come from the exercise's name (exercises.py).

Until a project's Hevy connector has written its first snapshot, Hevy's older cache ($SPORTS_CACHE_DIR/hevy/workouts.json)
is read in its place, through the connector's own conversion (one release; then the snapshot is the only way in).

    python3 strength_log.py          # sessions per connector, the duplicates found, the first and last day
"""
import json
from datetime import datetime, timedelta

import exercises
import snapshots
from config import CACHE_DIR, LOCAL_TZ, SOURCES

SAME_SESSION_S = 10 * 60  # two connectors' sessions starting this close are one session …
SAME_SESSION_OVERLAP = 0.5  # … or overlapping by at least this share of the shorter one (a watch started late)


def when(s: str) -> datetime:
    """A snapshot time (with an offset, or local time without one) as an aware datetime."""
    t = datetime.fromisoformat(s)
    return t if t.tzinfo else t.replace(tzinfo=LOCAL_TZ)


def same(a0: datetime, a1: datetime, b0: datetime, b1: datetime) -> bool:
    """Two sessions are one: starts within SAME_SESSION_S, or spans overlapping by SAME_SESSION_OVERLAP of the shorter."""
    if abs((a0 - b0).total_seconds()) <= SAME_SESSION_S:
        return True
    shorter = min((a1 - a0).total_seconds(), (b1 - b0).total_seconds())
    common = (min(a1, b1) - max(a0, b0)).total_seconds()
    return shorter > 0 and common / shorter >= SAME_SESSION_OVERLAP


def by_connector(legacy: bool = True) -> dict[str, dict[str, dict]]:
    """{connector: {id: session}} with each session's snapshot order in `_seen`, after overrides and deletions;
    `legacy`: Hevy's older cache stands in while Hevy has no snapshot yet."""
    out: dict[str, dict[str, dict]] = {}
    for p in snapshots.files("strength"):
        i = snapshots.stamp(p)
        doc = json.loads(p.read_text())
        mine = out.setdefault(snapshots.connector_of(p) or doc.get("source", "?").lower(), {})
        for s in doc["sessions"]:
            if s.get("deleted"):
                mine.pop(s["id"], None)
            else:
                mine[s["id"]] = {**s, "_seen": mine.get(s["id"], {}).get("_seen", i), "_label": doc.get("source")}
    if legacy and "hevy" not in out:
        old = CACHE_DIR / "hevy" / "workouts.json"
        if old.exists():
            from sources.hevy import convert
            out["hevy"] = {s["id"]: {**s, "_seen": "", "_label": "Hevy"} for s in convert(json.loads(old.read_text()))}
    return out


def sessions() -> list[dict]:
    """Every session, oldest first: the snapshot's fields plus `connector`, `label` (the app's name), `alt_ids`,
    aware `start_dt` / `end_dt`, and each exercise described (exercises.describe)."""
    every = [(c, s) for c, mine in by_connector().items() for s in mine.values()]
    order = SOURCES.get("strength") or []  # the same day: config.json → sources decides
    every.sort(key=lambda cs: (cs[1]["_seen"], order.index(cs[0]) if cs[0] in order else len(order), cs[1]["start"]))
    kept: list[dict] = []
    for c, s in every:
        start = when(s["start"])
        end = when(s["end"]) if s.get("end") else start + timedelta(minutes=s.get("minutes") or 0)
        twin = next((k for k in kept if k["connector"] != c and same(k["start_dt"], k["end_dt"], start, end)), None)
        if twin:
            twin["alt_ids"].append(s["id"])
            continue
        kept.append({**{k: v for k, v in s.items() if not k.startswith("_")}, "connector": c, "label": s["_label"],
                     "alt_ids": [], "start_dt": start, "end_dt": end,
                     "exercises": [exercises.describe(e) for e in s["exercises"]]})
    return sorted(kept, key=lambda s: s["start_dt"])


def labels() -> list[str]:
    """The apps the sessions came from, most sessions first (how the pages name the gym log: "Hevy", "Strong and Hevy")."""
    n: dict[str, int] = {}
    for s in sessions():
        n[s["label"]] = n.get(s["label"], 0) + 1
    return sorted(n, key=lambda k: -n[k])


def write_changes(connector: str, label: str, current: list[dict], complete: bool = True, today=None, gone: list[str] = ()):
    """A connector's pull → a snapshot of what changed since its previous ones (None when nothing did). `complete`: the
    pull holds everything the source has (a whole export, a full API listing), so a session missing from it was deleted.
    `gone`: ids the connector knows are gone even when the pull isn't complete (a second copy of a session)."""
    from datetime import date
    before = {k: {x: y for x, y in v.items() if not x.startswith("_")} for k, v in by_connector(legacy=False).get(connector, {}).items()}
    now = {s["id"]: s for s in current}
    changed = [s for i, s in now.items() if before.get(i) != s]
    known_gone = set(gone)
    gone = [{"id": i, "deleted": True} for i in before if i not in now and (complete or i in known_gone)]
    if not changed and not gone:
        return None
    out = snapshots.path_for("strength", (today or date.today()).isoformat(), connector)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():  # a second pull the same day: this day's file keeps both
        prev = json.loads(out.read_text())["sessions"]
        keep = {s["id"]: s for s in prev}
        keep.update({s["id"]: s for s in changed + gone})
        changed, gone = [s for s in keep.values() if not s.get("deleted")], [s for s in keep.values() if s.get("deleted")]
    out.write_text(json.dumps({"source": label, "fetched": datetime.now().isoformat(timespec="minutes"),
                               "sessions": sorted(changed, key=lambda s: s["start"]) + gone},
                              ensure_ascii=False, separators=(",", ":")) + "\n")
    return out


def main():
    ss = sessions()
    if not ss:
        print("no strength sessions (no strength_* snapshots, no Hevy cache)")
        return
    n: dict[str, int] = {}
    for s in ss:
        n[s["connector"]] = n.get(s["connector"], 0) + 1
    dup = sum(len(s["alt_ids"]) for s in ss)
    print(f"{len(ss)} sessions ({ss[0]['start'][:10]} → {ss[-1]['start'][:10]}): "
          + ", ".join(f"{k} {v}" for k, v in n.items()) + (f"; {dup} duplicates from a second connector" if dup else ""))


if __name__ == "__main__":
    main()
