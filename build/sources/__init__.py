"""Connectors: where the data comes from (docs/connectors.md).

A connector is one source (Strava's MCP, intervals.icu, Hevy, a folder of files…). It declares the capabilities it
provides, and turns what the source gives into the engine's own files: snapshots in data/snapshots/ (formats in
../schemas/), activity files or the cache. Nothing after it knows which source the data came from: a run from
intervals.icu is read exactly like a run from Strava. So adding a source means adding a connector, never changing
the metrics or the pages.

A connector is a Python file: the engine's in this folder, the athlete's own in `sources/` in the project folder
(same contract, like plugins). Module-level names:

    REQUIRES = 1                          # the connector contract version it was written for (VERSION below)
    LABEL = "intervals.icu"               # as the athlete knows it
    KIND = "script"                       # script: refresh.py runs it · agent: an MCP, the agent follows its .md
                                          # files: the athlete puts files in a folder
    PROVIDES = {"wellness"}               # capabilities (CAPABILITIES below)
    ENV = ["INTERVALS_API_KEY"]           # environment variables it needs (script)
    PACKAGES = []                         # Python packages it needs beyond the standard library (only unofficial
                                          # connectors: the engine itself is stdlib only); missing = skipped, said why
    COST = "free"                         # what the athlete pays for it, in a few words
    OFFICIAL = True                       # the source's own, documented way in (not a login scraper)
    TESTED = "live"                       # live: run on a real account · sample: only on saved sample answers
    SETUP = "…"                           # how to connect it, for the athlete (one paragraph, plain words)

A script connector also runs as a program: `python3 -m sources.<name> [capability …]` from build/ (none = all it
provides), and pulls only what it's asked; so does a files connector with a main() (one that reads folders). An agent connector has `<name>.md` beside it, with one `## <capability>`
section per capability: the steps the agent follows (connectors.py plan lists them in order).
Which connector feeds each capability is `config.json → sources` (config.py → SOURCES).
"""
import importlib.util
import os
from dataclasses import dataclass
from pathlib import Path

from config import ROOT

VERSION = 1
HERE = Path(__file__).resolve().parent
OWN = ROOT / "sources"  # the athlete's own connectors

# What a connector can provide, in the order a refresh pulls them (the FIT files need the run list first, …).
CAPABILITIES = {
    "history": "the whole past: every run with its file (an archive or a folder of files)",
    "activities": "new runs since the history: name, date, distance, time, heart rate, shoe, tags",
    "gear": "shoes and their distance",
    "fit_files": "each new run's original file (laps, second-by-second data)",
    "training_effect": "the watch's own load and training effect per activity",
    "other_sports": "other sports' sessions (gym heart rate, football, climbing…) and their names",
    "wellness": "daily health: HRV, resting HR, sleep, the watch's training load",
    "strength": "gym sessions set by set",
    "workouts_out": "planned workouts sent to the watch",
    "calendar_out": "the plan's sessions and results sent to a calendar app, after the build (docs/calendar.md)",
}
KINDS = ("script", "agent", "files")


@dataclass(frozen=True)
class Connector:
    name: str
    label: str
    kind: str
    provides: frozenset
    env: tuple
    packages: tuple
    cost: str
    official: bool
    tested: str
    setup: str
    path: Path
    own: bool  # the athlete's, from sources/ in the project folder
    runnable: bool  # has main(): refresh.py runs it (every script connector; a files connector that reads folders)

    def missing_env(self) -> list[str]:
        return [v for v in self.env if not os.environ.get(v)]

    def missing_packages(self) -> list[str]:
        return [p for p in self.packages if importlib.util.find_spec(p) is None]

    def not_ready(self) -> str:
        """Why refresh.py can't run it now ("" when it can): a key not set, a package not installed."""
        env, pkgs = self.missing_env(), self.missing_packages()
        return "; ".join(filter(None, [f"{', '.join(env)} not set" if env else "",
                                       f"needs pip install {' '.join(pkgs)}" if pkgs else ""]))

    def instructions(self, capability: str | None = None) -> str:
        """An agent connector's steps: the whole .md, or one capability's `## ` section of it."""
        md = self.path.with_suffix(".md")
        if not md.exists():
            return ""
        text = md.read_text()
        if capability is None:
            return text
        parts = text.split("\n## ")
        return next(("## " + p).strip() for p in parts[1:] if p.split("\n", 1)[0].strip() == capability) or ""

    def command(self, capabilities) -> list[str]:
        """How refresh.py runs a script connector (build/ on PYTHONPATH, so it can import config)."""
        return [str(self.path), *sorted(capabilities, key=list(CAPABILITIES).index)]


def _load(path: Path, own: bool) -> Connector:
    spec = importlib.util.spec_from_file_location(f"connector_{'own_' if own else ''}{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if getattr(mod, "REQUIRES", None) != VERSION:
        raise ValueError(f"written for connector contract {getattr(mod, 'REQUIRES', None)}, this engine has {VERSION}")
    missing = [n for n in ("LABEL", "KIND", "PROVIDES") if not hasattr(mod, n)]
    if missing:
        raise ValueError(f"missing {', '.join(missing)}")
    if mod.KIND not in KINDS:
        raise ValueError(f"KIND {mod.KIND!r} is not one of {KINDS}")
    unknown = set(mod.PROVIDES) - CAPABILITIES.keys()
    if unknown:
        raise ValueError(f"unknown capabilities {sorted(unknown)}")
    if mod.KIND == "script" and not callable(getattr(mod, "main", None)):
        raise ValueError("a script connector needs a main() that pulls")
    if mod.KIND == "agent" and not path.with_suffix(".md").exists():
        raise ValueError(f"an agent connector needs {path.with_suffix('.md').name} with its steps")
    return Connector(name=path.stem, label=mod.LABEL, kind=mod.KIND, provides=frozenset(mod.PROVIDES),
                     env=tuple(getattr(mod, "ENV", ())), packages=tuple(getattr(mod, "PACKAGES", ())), cost=getattr(mod, "COST", ""), official=getattr(mod, "OFFICIAL", True),
                     tested=getattr(mod, "TESTED", "sample"), setup=getattr(mod, "SETUP", "").strip(), path=path, own=own,
                     runnable=callable(getattr(mod, "main", None)))


def load_all() -> tuple[dict[str, Connector], list[str]]:
    """Every connector by name, and the problems: one that fails to load is left out, never silently."""
    found, problems = {}, []
    for folder, own in ((HERE, False), (OWN, True)):
        for path in sorted(folder.glob("*.py")) if folder.is_dir() else []:
            if path.name.startswith("_"):
                continue
            try:
                c = _load(path, own)
            except Exception as e:  # noqa: BLE001: any failure is reported, not raised
                problems.append(f"{path}: skipped: {e}")
                continue
            if c.name in found:
                problems.append(f"{path}: skipped: the engine already has a connector named {c.name!r}; rename the file")
                continue
            found[c.name] = c
    return found, problems


def plan(sources: dict[str, list[str]], connectors: dict[str, Connector]) -> tuple[list[tuple[str, Connector]], list[str]]:
    """(capability, connector) in pull order for config.json → sources, and the problems (unknown names, a
    connector that doesn't provide that capability)."""
    steps, problems = [], []
    for cap in CAPABILITIES:
        for name in sources.get(cap, []):
            c = connectors.get(name)
            if c is None:
                problems.append(f"sources.{cap}: no connector named {name!r} (python3 build/connectors.py list)")
            elif cap not in c.provides:
                problems.append(f"sources.{cap}: {name} doesn't provide {cap} (it provides {', '.join(sorted(c.provides))})")
            else:
                steps.append((cap, c))
    return steps, problems
