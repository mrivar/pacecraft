"""Routes: how a watch's data reaches pacecraft, and what the athlete does to set it up (build/sources/routes.json).

    python3 routes.py                                   # the watches it knows
    python3 routes.py xiaomi --phone ios --strava no    # the routes for that watch, best first, with their steps
    python3 routes.py --route apple_healthfit            # one route: its config.json → sources and its steps
    python3 routes.py --gym                             # the gym apps it knows
    python3 routes.py --gym hevy --pro no               # one gym app: its config.json → sources.strength and its steps
    python3 routes.py --check                           # routes.json against the connectors (names, capabilities)

Apps (routes.json → apps) are the rest the athlete connects: Strava's MCP, COROS, intervals.icu and the gym apps
(`gym: true`: Hevy, Strong, Fitbod, JEFIT, or the watch's strength mode), which guide.py lists. A Strava subscription puts Strava's MCP first for runs, names and shoes; the watch's route still brings what Strava's
MCP can't (the files with heart rate, recovery). The setup skill and guide.py use it. Runs before config.json exists,
so it imports nothing from the engine but the JSON (except --check).
"""
import argparse
import json
import sys
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent / "sources" / "routes.json").read_text())
WATCHES, ROUTES, GUIDES, APPS = DATA["watches"], DATA["routes"], DATA["guides"], DATA["apps"]
GYM = {k: a for k, a in APPS.items() if a.get("gym")}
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


def app_of(connector: str) -> str | None:
    """The app a connector belongs to (hevy_csv → hevy), or None (the history, folders)."""
    return next((k for k, a in APPS.items() if connector in a["connectors"]), None)


def gym_connector(app: str, paid: bool = False) -> str:
    """The connector for a gym app: the first one whose paid plan (`needs`) the athlete has, else the first that needs none
    (an app whose every way in is paid, such as Strava's: its first one, which the steps say needs it)."""
    a = GYM[app]
    return next((c for c in a["connectors"] if paid or c not in a.get("needs", {})), a["connectors"][0])


def gym_steps(app: str, connector: str) -> list[dict]:
    """The steps for a gym app's connector, as steps() gives a route's."""
    return [{"guide": g, "title": GUIDES[g]["title"], "who": st["who"], "text": st["text"].replace("<connector>", connector),
             "level": st.get("level", "")} for g in GYM[app].get("guides", {}).get(connector, []) for st in GUIDES[g]["steps"]]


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
    for k, a in APPS.items():
        for c in a["connectors"]:
            if c not in connectors:
                problems.append(f"apps.{k}: no connector {c!r}")
            elif a.get("gym") and "strength" not in connectors[c].provides:
                problems.append(f"apps.{k}: {c} doesn't provide strength")
        for c, gs in a.get("guides", {}).items():
            problems += [f"apps.{k}.guides.{c}: no guide {g!r}" for g in gs if g not in GUIDES]
            if c not in a["connectors"]:
                problems.append(f"apps.{k}.guides: {c} isn't one of its connectors")
    strength = {n for n, c in connectors.items() if "strength" in c.provides}
    problems += [f"connector {n} provides strength but no app in routes.json → apps names it" for n in sorted(strength - {c for a in APPS.values() for c in a["connectors"]})]
    used = {g for d in ROUTES.values() for g in d["guides"]} | {g for a in APPS.values() for gs in a.get("guides", {}).values() for g in gs}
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
    ap.add_argument("--gym", nargs="?", const="", metavar="APP", help="the gym apps, or one of them: its connector and steps")
    ap.add_argument("--pro", choices=["yes", "no"], default="no", help="with --gym: has the app's paid plan (Hevy Pro)?")
    args = ap.parse_args()
    sub = args.strava == "yes"
    if args.check:
        problems = check()
        for p in problems:
            print(f"problem: {p}")
        print(f"{len(WATCHES)} watches, {len(ROUTES)} routes, {len(APPS)} apps, {len(GUIDES)} guides: {len(problems)} problems")
        sys.exit(1 if problems else 0)
    if args.gym is not None:
        if not args.gym:
            for k, a in GYM.items():
                print(f"{k:10} {a['label']}: {a['what']}")
            return
        if args.gym not in GYM:
            sys.exit(f"unknown gym app {args.gym!r}: one of {', '.join(GYM)}")
        c = gym_connector(args.gym, args.pro == "yes")
        a = GYM[args.gym]
        print(f"{a['label']} → config.json → sources: {json.dumps({'strength': c})}"
              + (f" (needs {a['needs'][c]})" if c in a.get("needs", {}) else ""))
        others = [x for x in a["connectors"] if x != c]
        if others:
            print("   or: " + ", ".join(f"{x}" + (f" (needs {a['needs'][x]})" if x in a.get("needs", {}) else "") for x in others))
        for i, st in enumerate(gym_steps(args.gym, c), 1):
            print(f"   {i}. [{st['who']}] {st['text']}" + ("  (check: from forums or the app listing)" if st["level"] == "check" else ""))
        for g in a.get("guides", {}).get(c, []):
            if GUIDES[g].get("note"):
                print(f"   note: {GUIDES[g]['note']}")
        return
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
