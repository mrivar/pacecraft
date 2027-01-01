"""Render index.html, plan.html, reviews.html, load.html, recovery.html, fitness.html, strength.html, races.html, history.html and run.html
(+ assets/runs/, a data file per run) from data/.

    python3 metrics.py && python3 build.py

Inputs: data/runs.json, data/activities.json and data/strength.json (metrics.py), data/races.json,
data/observations.json, data/snapshots/coros_*.json (merged into data/health.json here).
Also writes data/load.json: the 28-day load balance and verdict that /sports-run-review reads.

The pages live in pages/ (one module per page; common = shared data, helpers and the slots plugins fill).
"""

import sys

sys.dont_write_bytecode = True  # no __pycache__ in build/pages/

import template  # noqa: E402
from pages.common import LEFT_OUT_WHY, ROOT, shown  # noqa: E402
from pages.fitness import fitness  # noqa: E402
from pages.history import history  # noqa: E402
from pages.load import load_page  # noqa: E402
from pages.overview import overview  # noqa: E402
from pages.plan import plan_page  # noqa: E402
from pages.races import races_page  # noqa: E402
from pages.recovery import recovery  # noqa: E402
from pages.reviews import reviews_page  # noqa: E402
from pages.run import run_page  # noqa: E402
from pages.strength import strength_page  # noqa: E402


def main():
    """python3 build.py [--slots]: --slots also lists every page's slots (docs/plugins.md)."""
    template.write_assets(ROOT)
    # index.html last: it reads data/load.json, written by load_page()
    pages = (("load.html", load_page), ("recovery.html", recovery), ("fitness.html", fitness), ("strength.html", strength_page), ("races.html", races_page),
             ("history.html", history), ("plan.html", plan_page), ("reviews.html", reviews_page), ("run.html", run_page), ("index.html", overview))
    written = []
    for name, fn in pages:
        if not shown(name):  # a module that's off, or nothing to show for this athlete (pages/common.py → LEFT_OUT_WHY)
            if name == "load.html" and name in LEFT_OUT_WHY:
                fn()  # still writes data/load.json (no verdict without heart rate), which the overview and the reviews read
            if (ROOT / name).exists():  # built before: an old link or bookmark would open stale numbers
                (ROOT / name).unlink()
                print("removed", name, f"({LEFT_OUT_WHY.get(name, 'its module is off')})")
            continue
        (ROOT / name).write_text(fn())
        print("wrote", name)
        written.append(name)
    if "--slots" in sys.argv:
        from pages.common import SLOT_NAMES
        for name, _ in pages:
            if SLOT_NAMES.get(name):
                print(f"{name}: " + ", ".join(SLOT_NAMES[name]))
    from pages.common import INSIGHTS, PLUGIN_PROBLEMS, SLOT_NAMES, plugins
    wanted = [(p._name, pg, nm) for p in plugins() for pg, nm in getattr(p, "SLOTS", {})]
    wanted += [("data/insights.json", e["page"], e["slot"]) for e in INSIGHTS]
    for who, pg, nm in wanted:  # a slot that's gone would show nothing, silently
        if pg in written and nm not in SLOT_NAMES[pg]:
            PLUGIN_PROBLEMS.append((who, pg, f'the slot "{nm}" no longer exists (build.py --slots lists them)'))
    import guide  # guide.html: setup checklist while setting up, the athlete's guide after (linked from every header)
    guide.main()
    try:  # the plan as calendar events (assets/plan.ics, docs/calendar.md); never stops the build
        import calendar_sync
        calendar_sync.main()
    except Exception as e:  # noqa: BLE001
        print(f"calendar: not written ({type(e).__name__}: {e})")
    if PLUGIN_PROBLEMS:  # the pages were built, with a warning box where each plugin's content should be
        print(f"\nPLUGIN PROBLEMS ({len(PLUGIN_PROBLEMS)}): the pages were built without this content (docs/plugins.md)")
        for plugin, page_name, msg in PLUGIN_PROBLEMS:
            print(f"  {plugin}{f' on {page_name}' if page_name else ''}: {msg}")


if __name__ == "__main__":
    main()
