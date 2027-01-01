"""The streets behind a race's map (run.html), downloaded once per area from OpenStreetMap and kept in the cache.

    python3 streets.py            # which races have streets, and the areas it would ask for; asks for nothing
    python3 streets.py --fetch    # download the missing ones

Races only: asking for an area tells OpenStreetMap's server (Overpass) where it is. That's public for a race; for a training run it's
where you live, so those maps have no streets. Races marked `own_course` in races.json (virtual races, group runs) are left out too.
Editions of a race, and races inside an area already there, share it. Writes $SPORTS_CACHE_DIR/streets/<id of the race it was
fetched for>.json: {box, far (where it ends), origin, roads {class: svg path}, names}, in metres from the origin, y down. The build copies the ones a
race uses to assets/streets/. © OpenStreetMap contributors (ODbL): the map says so, keep that line.
"""
import argparse
import json
import math
import sys
import time
import urllib.parse
import urllib.request

from config import CACHE_DIR, ROOT

API = "https://overpass-api.de/api/interpreter"
DIR = CACHE_DIR / "streets"
NEAR = 1000           # m around the route with every street; beyond it, up to the map's shape, main roads and parks only
SHAPES = 0.8, 1.6     # the map's card, width / height: from a phone to one wide column; the wide box fills them all
MARGIN = 1.2          # the whole route is drawn with this much room around it
SIMPLIFY = 2.5        # m: points closer than this to the line are dropped
MIN_PARK = 4000       # m²
PAUSE = 5             # s between requests
CLASS = {"motorway": "a", "trunk": "a", "primary": "b", "secondary": "b", "tertiary": "c"}  # the rest: d
MAIN = "motorway|trunk|primary|secondary|tertiary"
KX, KY = 111320, 110574  # m per degree


def track_box(i):
    """(south, west, north, east) of a run's route, or None."""
    f = CACHE_DIR / "tracks" / f"{i}.json"
    tr = json.loads(f.read_text()) if f.exists() else None
    return (min(tr["lat"]), min(tr["lon"]), max(tr["lat"]), max(tr["lon"])) if tr and len(tr["t"]) > 10 else None


def inside(a, b):
    return a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3]


def grow(b, m):
    """A box with m metres more on each side, to ~10 m."""
    y, x = m / KY, m / (KX * math.cos(math.radians(b[0])))
    return tuple(round(v, 4) for v in (b[0] - y, b[1] - x, b[2] + y, b[3] + x))


def wide(route, near):
    """What a map of the whole route can show, whatever its card's shape, and at least the near box."""
    b = route
    kx = KX * math.cos(math.radians(b[0]))
    w, h = (b[3] - b[1]) * kx, (b[2] - b[0]) * KY
    x, y = (max(w, h * SHAPES[1]) * MARGIN - w) / 2 / kx, (max(h, w / SHAPES[0]) * MARGIN - h) / 2 / KY
    return tuple(round(f(v, n), 4) for f, v, n in zip((min, min, max, max), (b[0] - y, b[1] - x, b[2] + y, b[3] + x), near))


def areas():
    """{id: area} of the downloaded ones."""
    return {f.stem: json.loads(f.read_text()) for f in sorted(DIR.glob("*.json"))}


def holds(route, box, far):
    """Whether an area has every street along a route, and something to show all around it."""
    return inside(route, box) and inside(wide(route, route), far)


def far_box(a):
    """An area's wide box in degrees (its file has it in metres, as the map needs it)."""
    (la0, lo0), (x0, y0, x1, y1) = a["origin"], a["far"]
    kx = KX * math.cos(math.radians(la0))
    return la0 - y1 / KY - 1e-4, lo0 + x0 / kx - 1e-4, la0 - y0 / KY + 1e-4, lo0 + x1 / kx + 1e-4


def area_of(box, have):
    """The smallest downloaded area that holds a route."""
    fit = [(k, a) for k, a in have.items() if a.get("far") and holds(box, a["box"], far_box(a))]
    return min(fit, key=lambda z: (z[1]["box"][2] - z[1]["box"][0]) * (z[1]["box"][3] - z[1]["box"][1]))[0] if fit else None


def simplify(p):
    if len(p) < 3:
        return p
    (x0, y0), (x1, y1) = p[0], p[-1]
    length = math.hypot(x1 - x0, y1 - y0)
    off = [(abs((y1 - y0) * (x - x0) - (x1 - x0) * (y - y0)) / length if length else math.hypot(x - x0, y - y0)) for x, y in p[1:-1]]
    k = max(range(len(off)), key=off.__getitem__)
    return [p[0], p[-1]] if off[k] < SIMPLIFY else simplify(p[:k + 2])[:-1] + simplify(p[k + 1:])


def area_m2(p):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2


def query(near, far):
    n, f = (",".join(map(str, b)) for b in (near, far))
    return (f'[out:json][timeout:90];(way["highway"~"^({MAIN})(_link)?$"]({f});'
            f'way["highway"~"^(residential|living_street|pedestrian|unclassified)$"]({n});'
            f'way["leisure"="park"]({f});relation["leisure"="park"]({f});way["natural"="water"]({f});relation["natural"="water"]({f});'
            f'way["natural"="coastline"]({f}););out geom({f});')


def parse(doc, near, far):
    """Overpass's answer as one SVG path per class, in metres from the area's south-west corner."""
    la0, lo0 = near[0], near[1]
    kx = KX * math.cos(math.radians(la0))
    xy = lambda q: (round((q["lon"] - lo0) * kx), round((la0 - q["lat"]) * KY))
    paths, names = {k: [] for k in "abcdpws"}, {}

    def add(k, geometry):
        part = []
        for q in [*geometry, None]:  # null points: where the way leaves the box
            if q is not None:
                part.append(xy(q))
                continue
            if len(part) > 1 and not (k in "pw" and area_m2(part) < MIN_PARK):
                paths[k].append("M" + "L".join(f"{x} {y}" for x, y in simplify(part)) + ("Z" if k in "pw" else ""))
            part = []

    for e in doc["elements"]:
        g = e.get("tags") or {}
        if hw := g.get("highway"):
            k = CLASS.get(hw.replace("_link", ""), "d")
            add(k, e.get("geometry") or [])
            if g.get("name") and k != "d":  # the name goes on the street's longest straight piece
                pts = [xy(q) if q else None for q in e.get("geometry") or []]
                for a, b in zip(pts, pts[1:]):
                    if a and b and (n := math.hypot(a[0] - b[0], a[1] - b[1])) > names.get(g["name"], [35])[0]:
                        names[g["name"]] = [n, (a[0] + b[0]) // 2, (a[1] + b[1]) // 2, round(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))), k]
            continue
        k = "s" if g.get("natural") == "coastline" else "w" if g.get("natural") == "water" else "p"
        for geometry in [e["geometry"]] if "geometry" in e else [m["geometry"] for m in e.get("members", []) if m.get("role") == "outer" and "geometry" in m]:
            add(k, geometry)
    order = sorted(names.items(), key=lambda n: (n[1][4], -n[1][0]))  # main roads get their name first
    corner = lambda la, lo: xy({"lat": la, "lon": lo})
    return {"box": near, "far": [*corner(far[2], far[1]), *corner(far[0], far[3])], "origin": [la0, lo0], "roads": {k: "".join(v) for k, v in paths.items() if v}, "names": [[n, *v[1:]] for n, v in order]}


def fetch(route, near):
    far = wide(route, near)
    req = urllib.request.Request(API, data=urllib.parse.urlencode({"data": query(near, far)}).encode(), headers={"User-Agent": "pacecraft"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                doc = json.load(r)
            if doc.get("remark"):  # out of time or memory: the answer is cut short
                raise OSError(doc["remark"])
            return parse(doc, near, far)
        except OSError as e:  # includes HTTP 429 / 504: the server is busy
            if attempt == 3:
                raise
            print(f"  {e}; trying again", file=sys.stderr)
            time.sleep(20 * (attempt + 1))


def missing(races, have):
    """[(race, its route's box, the box with every street)] to ask for, the biggest first so that it can hold others."""
    todo, size = [], lambda b: (b[2] - b[0]) * (b[3] - b[1])
    boxes = [(x, b) for x in races if not x.get("own_course") and (b := track_box(x["id"])) and not area_of(b, have)]
    for x, b in sorted(boxes, key=lambda z: -size(z[1])):
        if not any(holds(b, n, wide(q, n)) for _, q, n in todo):
            todo.append((x, b, grow(b, NEAR)))
    return todo


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fetch", action="store_true", help="download the missing areas")
    args = ap.parse_args()
    f = ROOT / "data" / "races.json"
    races = json.loads(f.read_text())["races"] if f.exists() else []
    every = areas()
    have = {k: a for k, a in every.items() if a.get("far")}  # older files don't say how far they go: asked for again
    todo = missing(races, have)
    out = [x for x in races if x.get("own_course")]
    print(f"{len(have)} areas downloaded; {len(todo)} to ask for" + (f"; left out (own_course): {', '.join(x['date'] for x in out)}" if out else ""))
    failed = 0
    for n, (x, route, box) in enumerate(todo):
        print(f"  {x['date']} {x['name']}", flush=True)
        if not args.fetch:
            continue
        if n:
            time.sleep(PAUSE)
        try:
            doc = fetch(route, box)
        except OSError as e:
            failed += 1
            print(f"    not downloaded: {e}")
            continue
        DIR.mkdir(parents=True, exist_ok=True)
        (DIR / f"{x['id']}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
        print(f"    {(DIR / f'{x['id']}.json').stat().st_size / 1000:.0f} kB")
    if args.fetch and not failed:
        for k in every.keys() - have.keys() - {x["id"] for x, _, _ in todo}:  # older files, covered by the new ones
            (DIR / f"{k}.json").unlink()
    if todo and not args.fetch:
        print("--fetch downloads them (it tells OpenStreetMap's server those areas, nothing else)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
