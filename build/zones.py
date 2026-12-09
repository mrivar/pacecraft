"""Heart-rate zones from what the athlete knows, when their runs can't give them (no HR, too few hard efforts).

    python3 zones.py --zones 150,157,165,171 [--max 190] [--rest 52]   # copied from their watch / app / coach
    python3 zones.py --lthr 172 [--max 190] [--rest 52]                 # threshold HR from a lab test or the watch
    python3 zones.py --test30 172 [--rest 52]                           # 30-min solo time trial: avg HR of the last 20 min
    python3 zones.py --max 190 [--rest 52]                              # a max HR they trust (seen in a hard race finish)
    python3 zones.py --age 38 [--rest 52]                               # last resort: max HR from age
    ... --write                                                         # also put it in config.json → hr

Prints the `hr` block for config.json, with `hr.note` saying where it comes from and how sure it is, and the
setup page's `zones` value. Methods, most to least certain:

- **zones**: the athlete's own zones (upper bounds of Z1–Z4). LT1 = top of Z1; LTHR = top of Z4 + 1 unless given.
- **lthr / test30**: LTHR measured; Friel's running zones (Z1 < 85% of LTHR, Z2 85–89%, Z3 90–94%, Z4 95–99%,
  Z5 ≥ 100%; Friel, TrainingPeaks). The 30-minute test: run as hard as you can hold for 30 minutes alone, rested;
  the average HR of the last 20 minutes ≈ LTHR (same source).
- **max**: LTHR ≈ 90% of max HR (rule of thumb: trained runners sit around 85–92%), then Friel's zones.
- **age**: max HR = 208 − 0.7 × age (Tanaka, Monahan & Seals 2001, J Am Coll Cardiol 37:153–156; about ±10 bpm for
  one person), then as max. Rough: replace it as soon as the runs or a test say better.

LT1 (the easy limit) = top of Z1; the reference HR (`hr.ref`) = LT1 − 5 rounded down to 5 (docs/metrics.md).
Resting HR, if not given: 60, marked as a guess (it only weights the load formula).
"""

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from guide import ROOT  # noqa: E402  (works before config.json is complete)

FRIEL = (0.85, 0.90, 0.95)  # lower bounds of Z2, Z3, Z4 as a share of LTHR; Z5 starts at LTHR
LTHR_OF_MAX = 0.90
SOURCES = {"friel": "Friel's running zones (TrainingPeaks, Joe Friel's quick guide to setting zones)",
           "tanaka": "Tanaka, Monahan & Seals 2001 (208 − 0.7 × age, about ±10 bpm)"}


def friel(lthr):
    b = [round(f * lthr) for f in FRIEL] + [lthr]
    return [[0, b[0] - 1], [b[0], b[1] - 1], [b[1], b[2] - 1], [b[2], b[3] - 1], [b[3], 999]]


def build(a):
    """(hr block, setup.json zones value)."""
    rest = a.rest or 60
    rest_txt = f"Resting HR {a.rest}" if a.rest else "Resting HR 60 is a guess (it only weights the load formula)"
    if a.zones:
        ups = [int(x) for x in a.zones.split(",")]
        if len(ups) != 4 or ups != sorted(ups):
            sys.exit("--zones takes the upper bounds of Z1–Z4, rising: e.g. 150,157,165,171")
        lthr = a.lthr or ups[3] + 1
        zones = [[0, ups[0]], [ups[0] + 1, ups[1]], [ups[1] + 1, ups[2]], [ups[2] + 1, ups[3]], [ups[3] + 1, 999]]
        mx = a.max or round(lthr / LTHR_OF_MAX)
        how = (f"Zones as the athlete gave them (watch, app or coach); LTHR {lthr}"
               + ("" if a.lthr else " = top of Z4 + 1") + (f", max {mx}" if a.max else f", max ≈ LTHR / {LTHR_OF_MAX} (rule of thumb)"))
        src = "athlete"
    elif a.lthr or a.test30:
        lthr = a.lthr or a.test30
        zones, mx = friel(lthr), a.max or round(lthr / LTHR_OF_MAX)
        how = ((f"LTHR {lthr} from a 30-min solo time trial (average HR of the last 20 min)" if a.test30 else
                f"LTHR {lthr} as the athlete gave it (lab test or watch)") + f"; {SOURCES['friel']}"
               + ("" if a.max else f"; max ≈ LTHR / {LTHR_OF_MAX} (rule of thumb)"))
        src = "athlete"
    elif a.max or a.age:
        mx = a.max or round(208 - 0.7 * a.age)
        lthr = round(LTHR_OF_MAX * mx)
        zones = friel(lthr)
        how = ((f"Max HR {mx} as the athlete gave it" if a.max else f"Max HR {mx} from age {a.age}: {SOURCES['tanaka']}")
               + f"; LTHR ≈ {round(LTHR_OF_MAX * 100)}% of max (rule of thumb); {SOURCES['friel']}. "
               "Rough: replace with a 30-min test or the runs' own HR as soon as possible")
        src = "estimate"
    else:
        sys.exit(__doc__)
    lt1 = zones[0][1]
    hr = {"rest": rest, "max": mx, "lt1": lt1, "lthr": lthr, "ref": 5 * ((lt1 - 5) // 5), "zones": zones,
          "note": f"{how}. LT1 (easy limit) = top of Z1. {rest_txt}."}
    return hr, src


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zones", help="upper bounds of Z1–Z4, e.g. 150,157,165,171")
    for k in ("lthr", "test30", "max", "age", "rest"):
        ap.add_argument(f"--{k}", type=int)
    ap.add_argument("--write", action="store_true", help="put it in config.json → hr (and data/setup.json → zones)")
    a = ap.parse_args()
    hr, src = build(a)
    print(json.dumps({"hr": hr}, ensure_ascii=False, indent=1))
    print(f"setup.json → zones: {src}")
    if a.write:
        cfg_p = ROOT / "config.json"
        if not cfg_p.exists():
            sys.exit(f"{cfg_p} doesn't exist yet: write it first (sports-setup step 3)")
        cfg = json.loads(cfg_p.read_text())
        cfg["hr"] = {**{k: v for k, v in cfg.get("hr", {}).items() if k == "zones_compare"}, **hr}
        cfg_p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
        st_p = ROOT / "data" / "setup.json"
        if st_p.exists():
            st = json.loads(st_p.read_text())
            st["zones"] = src
            st_p.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n")
        print(f"wrote {cfg_p}" + (" and data/setup.json" if st_p.exists() else ""))


if __name__ == "__main__":
    main()
