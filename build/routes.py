"""Routes: how a watch's data reaches pacecraft, and what the athlete does to set it up (build/sources/routes.json).

    python3 routes.py                                   # the watches it knows
    python3 routes.py xiaomi --phone ios --strava no    # the routes for that watch, best first, with their steps
    python3 routes.py --route apple_healthfit            # one route: its config.json → sources and its steps
    python3 routes.py --check                           # routes.json against the connectors (names, capabilities)

A Strava subscription puts Strava's MCP first for runs, names and shoes; the watch's route still brings what Strava's
MCP can't (the files with heart rate, recovery). The setup skill and guide.py use it. Runs before config.json exists,
so it imports nothing from the engine but the JSON (except --check).
"""
import argparse
import json
import sys
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent / "sources" / "routes.json").read_text())
WATCHES, ROUTES, GUIDES = DATA["watches"], DATA["routes"], DATA["guides"]
STRAVA_FIRST = ("activities", "gear", "other_sports")  # what Strava's MCP brings best (names, tags, shoes)


def route_ids(watch: str, phone: str = "any") -> list[str]:
    r = WATCHES[watch]["routes"]
    return r.get(phone) or r.get("any") or next(iter(r.values()))


def recommend(watch: str, phone: str = "any", strava_subscription: bool = False) -> list[str]:
    """The watch's routes, best first, for that phone; Strava's MCP first with a subscription."""
    ids = route_ids(watch, phone)
    return (["strava_mcp"] if strava_subscription else []) + [i for i in ids if not (ROUTES[i].get("needs_subscription") and not strava_subscription)]


def sources_for(route: str, strava_subscription: bool = False) -> dict[str, list[str]]:
    """config.json → sources for a route; with a subscription, Strava's MCP first for runs, names and shoes (the
    route's copy of a run then fills in its file and heart rate: docs/connectors.md → The same run from two sources)."""
    out = {k: [v] for k, v in ROUTES[route]["sources"].items()}
    if strava_subscription and route != "strava_mcp":
        for cap, conn in ROUTES["strava_mcp"]["sources"].items():
            out[cap] = [conn] + [c for c in out.get(cap, []) if c != conn] if cap in STRAVA_FIRST else out.get(cap, [conn])
    return out


def steps(route: str, watch: str | None = None) -> list[dict]:
    """The route's guide steps for that watch: [{guide, title, who, text, level}], plus each guide's note."""
    out = []
    for g in ROUTES[route]["guides"]:
        guide = GUIDES[g]
        for s in guide["steps"]:
            if "for" in s and watch not in s["for"]:
                continue
            out.append({"guide": g, "title": guide["title"], "who": s["who"], "text": s["text"], "level": s.get("level", "")})
    return out


def notes(route: str) -> list[str]:
    return [GUIDES[g]["note"] for g in ROUTES[route]["guides"] if GUIDES[g].get("note")]


def check() -> list[str]:
    """Problems in routes.json: unknown routes, guides or connectors, a connector that doesn't provide its capability."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sources import CAPABILITIES, load_all  # needs config.json (the registry reads the project's own connectors)
    connectors, problems = load_all()
    for w, d in WATCHES.items():
        for phone, ids in d["routes"].items():
            problems += [f"watches.{w}.{phone}: no route {i!r}" for i in ids if i not in ROUTES]
    for r, d in ROUTES.items():
        problems += [f"routes.{r}: no guide {g!r}" for g in d["guides"] if g not in GUIDES]
        for cap, conn in d["sources"].items():
            if cap not in CAPABILITIES:
                problems.append(f"routes.{r}: unknown capability {cap!r}")
            elif conn not in connectors:
                problems.append(f"routes.{r}.{cap}: no connector {conn!r}")
            elif cap not in connectors[conn].provides:
                problems.append(f"routes.{r}.{cap}: {conn} doesn't provide it")
    used = {g for d in ROUTES.values() for g in d["guides"]}
    problems += [f"guides.{g}: no route uses it" for g in GUIDES if g not in used]
    return problems


def show(route: str, watch: str | None, sub: bool, rank: int | None = None):
    r = ROUTES[route]
    head = f"{rank}. " if rank else ""
    flags = ", ".join(filter(None, [r.get("cost"), "automatic" if r.get("auto") else "by hand", "unofficial" if r.get("official") is False else ""]))
    print(f"{head}{r['title']}  [{route}] ({flags})\n   {r['summary']}")
    print(f"   config.json → sources: {json.dumps(sources_for(route, sub))}")
    for i, s in enumerate(steps(route, watch), 1):
        print(f"   {i}. [{s['who']}] {s['text']}" + ("  (check: from forums or the app listing)" if s["level"] == "check" else ""))
    for n in notes(route):
        print(f"   note: {n}")
    if r.get("check"):
        print(f"   after: {r['check']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("watch", nargs="?", help=f"one of: {', '.join(WATCHES)}")
    ap.add_argument("--phone", choices=["ios", "android", "any"], default="any")
    ap.add_argument("--strava", choices=["yes", "no"], default="no", help="a Strava subscription (for its MCP)?")
    ap.add_argument("--route", help="show one route")
    ap.add_argument("--check", action="store_true", help="check routes.json against the connectors")
    args = ap.parse_args()
    sub = args.strava == "yes"
    if args.check:
        problems = check()
        for p in problems:
            print(f"problem: {p}")
        print(f"{len(WATCHES)} watches, {len(ROUTES)} routes, {len(GUIDES)} guides: {len(problems)} problems")
        sys.exit(1 if problems else 0)
    if args.route:
        if args.route not in ROUTES:
            sys.exit(f"no route {args.route!r}: one of {', '.join(ROUTES)}")
        return show(args.route, args.watch, sub)
    if not args.watch:
        for k, d in WATCHES.items():
            print(f"{k:12} {d['label']}  (phones: {', '.join(d['routes'])})")
        return
    if args.watch not in WATCHES:
        sys.exit(f"unknown watch {args.watch!r}: one of {', '.join(WATCHES)} (other for anything else)")
    print(f"{WATCHES[args.watch]['label']}, phone: {args.phone}, Strava subscription: {args.strava}. Best first:\n")
    for i, r in enumerate(recommend(args.watch, args.phone, sub), 1):
        show(r, args.watch, sub, i)
        print()


if __name__ == "__main__":
    main()
