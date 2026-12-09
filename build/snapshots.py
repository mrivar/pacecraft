"""The snapshot kinds in data/snapshots/: which files hold each, and their schema. One place for every reader.

A snapshot is named `<prefix><date>.json` and is only ever added, never edited; later ones override earlier ones (by id
or date). Kinds are named after what they hold, not where it came from: any connector that provides runs writes
`runs_<date>.json`, with its name in `source` (build/sources/). Older names are still read, so a project keeps its
snapshots as they are: `strava_runs_` and `strava_gear_` (before pacecraft had connectors).
"""
from pathlib import Path

from config import ROOT

DIR = ROOT / "data" / "snapshots"

# kind: (schema in ../schemas/, file prefixes: the current one first, then older ones still read). Checked in this
# order: a longer prefix before a shorter one it starts with (coros_te_ before coros_2…).
KINDS = {
    "runs": ("snapshot.runs", ("runs_", "strava_runs_")),
    "gear": ("snapshot.gear", ("gear_", "strava_gear_")),
    "strava_other": ("snapshot.strava_other", ("strava_other_",)),
    "coros_te": ("snapshot.coros_te", ("coros_te_",)),
    "coros_other": ("snapshot.coros_other", ("coros_other_",)),
    "coros": ("snapshot.coros", ("coros_2",)),  # coros_<date>.json: the date makes it unique among the coros_ kinds
    "wellness": ("snapshot.wellness", ("wellness_",)),
}


def stamp(p: Path) -> str:
    """A snapshot's date, from its name."""
    return p.stem.rsplit("_", 1)[1]


def kind_of(name: str) -> str | None:
    return next((k for k, (_, prefixes) in KINDS.items() if name.startswith(prefixes)), None)


def schema_of(name: str) -> str | None:
    k = kind_of(name)
    return KINDS[k][0] if k else None


def files(kind: str) -> list[Path]:
    """Every snapshot of a kind, oldest first (by date; on the same day an older name before the current one)."""
    prefixes = KINDS[kind][1]
    found = [p for p in DIR.glob("*.json") if p.name.startswith(prefixes) and kind_of(p.name) == kind]
    return sorted(found, key=lambda p: (stamp(p), p.name.startswith(prefixes[0])))


def path_for(kind: str, day: str) -> Path:
    """Where a new snapshot of a kind goes (current name)."""
    return DIR / f"{KINDS[kind][1][0]}{day}.json"
