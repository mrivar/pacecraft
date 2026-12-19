"""The connectors (build/sources/, docs/connectors.md): what each provides, what this project uses, what to do next.

    python3 connectors.py list                 # every connector: kind, capabilities, cost, official, tested
    python3 connectors.py plan                 # this project's refresh, in order: the agent's steps and the scripts
    python3 connectors.py show NAME [CAP]      # an agent connector's steps (one capability's section)
    python3 connectors.py check                # config.json → sources against the connectors; exit 1 on a problem
    python3 connectors.py pull NAME [ARGS…]    # run one script connector now (ARGS are passed on, e.g. --days 7)
    python3 connectors.py check-run [NAME] [-n 3]   # the newest runs of a connector (default: any): is their heart rate
                                                    # detailed enough for the pages? (a route's first check)

Which connector feeds each capability is config.json → sources (config.py → SOURCES).
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from config import ISOLATED, SOURCES  # noqa: E402
from sources import CAPABILITIES, load_all, plan  # noqa: E402

HERE = Path(__file__).resolve().parent
# A refresh pulls every capability but these: workouts go out to the watch from the run review, after the athlete's yes;
# the calendar is pushed after the build (refresh.py → push_calendars), from the events it writes
NOT_PULLED = {"workouts_out", "calendar_out"}


def env() -> dict:
    return {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(HERE), os.environ.get("PYTHONPATH")])),
            "PYTHONDONTWRITEBYTECODE": "1"}


def refresh_steps():
    """(steps, problems): this project's (capability, connector) pairs a refresh pulls, in order."""
    connectors, problems = load_all()
    steps, more = plan(SOURCES, connectors)
    return [(cap, c) for cap, c in steps if cap not in NOT_PULLED], problems + more


def scripts_to_run(steps):
    """[(connector, capabilities)] for the connectors refresh.py runs (scripts, and files connectors with a main()),
    each once, in the order of its first capability."""
    out = {}
    for cap, c in steps:
        if c.kind != "agent" and c.runnable:
            out.setdefault(c.name, (c, set()))[1].add(cap)
    return list(out.values())


# Heart rate detailed enough for the pages: a point at least every 10 s on average, no gap over a minute
HR_PER_MIN_OK, HR_GAP_OK = 6, 60


def hr_quality(stream: dict) -> tuple[str, str]:
    """(verdict, detail) for one run's stream: fine, coarse, or no heart rate."""
    t, hr = stream.get("t") or [], stream.get("hr") or []
    pts = [x for x, h in zip(t, hr) if h]
    if len(pts) < 2:
        return "no heart rate", "the file has none"
    minutes = (t[-1] - t[0]) / 60 or 1
    per_min, gap = len(pts) / minutes, max(b - a for a, b in zip(pts, pts[1:]))
    detail = f"{per_min:.0f} heart-rate points a minute, longest gap {gap:.0f} s, {minutes:.0f} min"
    return ("fine" if per_min >= HR_PER_MIN_OK and gap <= HR_GAP_OK else "coarse"), detail


def check_runs(name: str | None, n: int) -> int:
    """The newest runs of a connector (by its snapshots) or of any: file present, heart rate detailed enough. Exit 1 if
    a run's heart rate is coarse or missing."""
    import gzip
    import snapshots
    from config import CACHE_DIR
    from streams import parse_fit, parse_gpx, parse_tcx
    runs = {}
    for snap in snapshots.files("runs"):
        if name in (None, snapshots.connector_of(snap)) or name == json.loads(snap.read_text()).get("source"):
            runs.update({r["id"]: r for r in json.loads(snap.read_text())["runs"]})
    newest = sorted(runs.values(), key=lambda r: r["start_local"])[-n:]
    if not newest:
        print(f"no runs from {name or 'any connector'} yet: pull first (connectors.py pull …)")
        return 1
    bad = 0
    for r in newest:
        f = next(iter(sorted((CACHE_DIR / "fit").glob(f"{r['id']}.*"))), None)
        if not f:
            print(f"{r['start_local'][:16]}  {r['name']}: no file (summary only): no heart-rate analysis for this run")
            bad += 1
            continue
        raw = f.read_bytes()
        raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        stream = {".fit": parse_fit, ".gpx": parse_gpx, ".tcx": parse_tcx}[f.suffix](raw)
        verdict, detail = hr_quality(stream)
        bad += verdict != "fine"
        print(f"{r['start_local'][:16]}  {r['name']}: {verdict} ({detail})")
    if bad:
        print(f"→ {bad} of {len(newest)} not good enough for the heart-rate pages: try the route's next option, or "
              f"check that the watch's app passes heart rate on in full")
    else:
        print("→ heart rate detailed enough: this route works")
    return 1 if bad else 0


def cmd_list(connectors, problems):
    for c in sorted(connectors.values(), key=lambda c: (c.kind, c.name)):
        flags = [c.kind, c.cost or "?", "official" if c.official else "unofficial", f"tested: {c.tested}"]
        print(f"{c.name:16} {c.label}  ({', '.join(flags)}){'  [yours]' if c.own else ''}")
        print(f"{'':16} provides: {', '.join(k for k in CAPABILITIES if k in c.provides)}")
        if c.env or c.packages:
            print(f"{'':16} needs: {', '.join([*c.env, *(f'pip install {x}' for x in c.packages)])}")
    for p in problems:
        print(f"problem: {p}")


def cmd_plan():
    steps, problems = refresh_steps()
    print("This project's refresh, in order (config.json → sources):")
    for i, (cap, c) in enumerate(steps, 1):
        if c.kind == "agent":
            how = f"agent: follow build/sources/{c.path.name.replace('.py', '.md')} → ## {cap}"
            if c.own:
                how = f"agent: follow {c.path.with_suffix('.md')} → ## {cap}"
        elif c.kind == "script":
            why = c.not_ready()
            how = "script: refresh.py runs it" + (f" ({why}, so the last pull is used)" if why else "")
        elif c.runnable:
            how = "files: refresh.py reads the folders"
        else:
            how = "files: read in place; ask the athlete for new files if they add them by hand"
        print(f"{i:2}. {cap:16} ← {c.label} ({c.name}): {how}")
    print(f"{len(steps) + 1:2}. {'build':16} ← cd build && python3 refresh.py")
    for p in problems:
        print(f"problem: {p}")
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["list", "plan", "show", "check", "pull", "check-run"])
    ap.add_argument("rest", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    connectors, problems = load_all()
    if args.command == "list":
        cmd_list(connectors, problems)
    elif args.command == "plan":
        sys.exit(cmd_plan())
    elif args.command == "check":
        _, more = plan(SOURCES, connectors)
        for p in problems + more:
            print(f"problem: {p}")
        print("sources: " + "; ".join(f"{k} ← {', '.join(v)}" for k, v in SOURCES.items()))
        sys.exit(1 if problems or more else 0)
    elif args.command == "show":
        if not args.rest or args.rest[0] not in connectors:
            sys.exit(f"which connector? one of: {', '.join(sorted(connectors))}")
        c = connectors[args.rest[0]]
        text = c.instructions(args.rest[1] if len(args.rest) > 1 else None)
        print(text or (c.setup if c.kind != "agent" else f"{c.name} has no section for that"))
    elif args.command == "check-run":
        rest = list(args.rest)
        n = int(rest.pop(rest.index("-n") + 1)) if "-n" in rest else 3
        rest = [x for x in rest if x != "-n"]
        sys.exit(check_runs(rest[0] if rest else None, n))
    elif args.command == "pull":
        if not args.rest or args.rest[0] not in connectors or not connectors[args.rest[0]].runnable:
            sys.exit(f"which connector? one of: {', '.join(sorted(n for n, c in connectors.items() if c.runnable))}")
        if ISOLATED:
            sys.exit("isolated project (config.json → isolated): no API pulls")
        c = connectors[args.rest[0]]
        sys.exit(subprocess.run([sys.executable, str(c.path), *args.rest[1:]], cwd=HERE, env=env()).returncode)


if __name__ == "__main__":
    main()
